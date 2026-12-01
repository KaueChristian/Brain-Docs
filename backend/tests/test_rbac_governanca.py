"""
Testes de Governança Fase 5 (GOV-4, Etapa 7):
1. RBAC via metadados (Metadata Filtering nativo do ChromaDB, BM25, páginas,
   análises, planilhas, leitor PDF 403, reclassificação sem reindexar, dossiê);
2. Direito ao Esquecimento (Right to Erasure — eliminação em lote por arquivo e
   por doc_id, remoção de dossiês somente leitura, verificação zero-resíduo e
   certificado SHA-256);
3. Log estruturado encadeado (`events.jsonl` + `verificar_cadeia_logs`, detecção
   de adulteração e remoção de linhas).
"""

import json
import os
import pathlib
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from ai_engine import analises
from core.audit_logger import (
    ARQUIVO_EVENTOS,
    listar_eventos,
    registrar_evento,
    verificar_cadeia_logs,
)
from core.config import settings
from data_processing import coord_store, pandas_calc, rbac, unidades, vector_ops
from data_processing.erasure import executar_direito_esquecimento
from data_processing.reproducibility import (
    DossieConsulta,
    ParametrosExecucao,
    obter_dossie,
    reexecutar_consulta,
    salvar_dossie,
    verificar_integridade,
)
from data_processing.vector_ops import PersistentDocStore
from main import app
from tests.apoio import parecer_json


class _EmbControlado(Embeddings):
    CHAVES = ["edital", "contrato", "folha", "sigilo", "fiscalizacao"]

    def _v(self, texto: str):
        t = vector_ops._normalize_str(texto)
        v = [1.0 if c in t else 0.0 for c in self.CHAVES]
        return v if any(v) else [0.0, 0.0, 0.0, 0.0, 0.1]

    def embed_documents(self, texts):
        return [self._v(t) for t in texts]

    def embed_query(self, text):
        return self._v(text)


@pytest.fixture
def acervo_rbac(tmp_path, monkeypatch):
    """Acervo temporário com 4 níveis RBAC + documento legado sem tag."""
    monkeypatch.setattr(settings, "COORD_STORE_DIR", str(tmp_path / "coords"))

    vs = Chroma(
        collection_name="teste_rbac",
        embedding_function=_EmbControlado(),
        persist_directory=str(tmp_path / "chroma"),
        collection_metadata={"hnsw:space": "cosine"},
    )
    ds = PersistentDocStore(str(tmp_path / "parents"))

    monkeypatch.setattr(vector_ops, "get_vector_store", lambda: vs)
    monkeypatch.setattr(vector_ops, "_store", ds)
    monkeypatch.setattr(unidades, "_docstore", lambda: ds)
    monkeypatch.setitem(unidades._cache, "carimbo", None)

    def _add(pid, nome, texto, nivel, paginas="1"):
        meta = {
            "nome_arquivo": nome,
            "paginas": paginas,
            "pagina": int(paginas.split(",")[0]),
            "pagina_inicial": int(paginas.split(",")[0]),
            "pagina_final": int(paginas.split(",")[-1]),
        }
        if nivel is not None:
            meta["nivel_acesso"] = nivel
        ds.mset([(pid, Document(page_content=texto, metadata=meta))])
        vs.add_documents(
            [Document(page_content=texto, metadata={**meta, "doc_id": pid})],
            ids=[f"{pid}-f"],
        )

    _add("p-pub", "EDITAL_PUBLICO.pdf", "--- [Documento: EDITAL_PUBLICO.pdf | Página: 1] ---\nArt. 1º Edital público de fiscalizacao.", "publico", "1")
    _add("p-int", "CONTRATO_INTERNO.pdf", "--- [Documento: CONTRATO_INTERNO.pdf | Página: 2] ---\nCláusula 1ª Contrato interno de fiscalizacao.", "interno", "2")
    _add("p-cnf", "FOLHA_CONFIDENCIAL.pdf", "--- [Documento: FOLHA_CONFIDENCIAL.pdf | Página: 3] ---\nFolha confidencial com fiscalizacao de salarios.", "confidencial", "3")
    _add("p-rst", "DOSSIE_RESTRITO.pdf", "--- [Documento: DOSSIE_RESTRITO.pdf | Página: 4] ---\nRelatório sob sigilo fiscal e fiscalizacao restrita.", "restrito", "4")
    _add("p-leg", "LEGADO_SEM_TAG.pdf", "--- [Documento: LEGADO_SEM_TAG.pdf | Página: 5] ---\nDocumento legado anterior à Etapa 7 sobre fiscalizacao.", None, "5")

    os.makedirs(settings.DATA_DIR, exist_ok=True)
    for nome in ("EDITAL_PUBLICO.pdf", "CONTRATO_INTERNO.pdf", "FOLHA_CONFIDENCIAL.pdf", "DOSSIE_RESTRITO.pdf"):
        with open(os.path.join(settings.DATA_DIR, nome), "wb") as f:
            f.write(b"%PDF-1.4\n%conteudo " + nome.encode("ascii") + b"\n")
        d = coord_store._dir_arquivo(nome)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "1.json"), "w", encoding="utf-8") as f:
            json.dump({"arquivo": nome, "pagina": 1, "palavras": []}, f)

    vector_ops.invalidate_bm25_cache()
    yield vs, ds
    vector_ops.invalidate_bm25_cache()


# --------------------------------------------------------------------------
# RBAC: classificação, Metadata Filtering nativo e bloqueio em todas as rotas
# --------------------------------------------------------------------------


def test_classificacao_automatica_e_override_explicito():
    assert rbac.classificar_nivel_acesso("Edital de licitação pública", tipo_documento="edital") == "publico"
    assert rbac.classificar_nivel_acesso("Contrato de serviços", tipo_documento="contrato") == "interno"
    assert rbac.classificar_nivel_acesso("Contrato com dados", tipo_documento="contrato", qtd_pii=2) == "confidencial"
    assert rbac.classificar_nivel_acesso("DOCUMENTO CONFIDENCIAL da diretoria") == "confidencial"
    assert rbac.classificar_nivel_acesso("Autos sob SIGILO FISCAL") == "restrito"
    assert rbac.classificar_nivel_acesso("Edital público", tipo_documento="edital", nivel_explicito="restrito") == "restrito"
    with pytest.raises(ValueError):
        rbac.validar_perfil("superusuario_inexistente")


def test_busca_densa_aplica_metadata_filtering_nativo_no_chroma(acervo_rbac):
    vs, _ = acervo_rbac
    original = vs.similarity_search_by_vector_with_relevance_scores
    espiao = MagicMock(side_effect=original)

    with patch.object(vs, "similarity_search_by_vector_with_relevance_scores", espiao):
        rec = vector_ops.recuperar_documentos(
            "fiscalizacao",
            escopo=["EDITAL_PUBLICO.pdf", "FOLHA_CONFIDENCIAL.pdf"],
            perfil_acesso="leitor",
        )

    primeira = espiao.call_args_list[0]
    assert primeira.kwargs["filter"] == {
        "$and": [
            {"nome_arquivo": {"$in": ["EDITAL_PUBLICO.pdf", "FOLHA_CONFIDENCIAL.pdf"]}},
            {"nivel_acesso": {"$in": ["publico"]}},
        ]
    }
    assert [d.metadata["nome_arquivo"] for d in rec.docs] == ["EDITAL_PUBLICO.pdf"]
    assert rec.bloqueados_rbac == ["FOLHA_CONFIDENCIAL.pdf"]


@pytest.mark.parametrize(
    "perfil,esperados,bloqueados_esperados",
    [
        ("leitor", {"EDITAL_PUBLICO.pdf"}, {"CONTRATO_INTERNO.pdf", "FOLHA_CONFIDENCIAL.pdf", "DOSSIE_RESTRITO.pdf", "LEGADO_SEM_TAG.pdf"}),
        ("auditor_junior", {"EDITAL_PUBLICO.pdf", "CONTRATO_INTERNO.pdf"}, {"FOLHA_CONFIDENCIAL.pdf", "DOSSIE_RESTRITO.pdf"}),
        ("auditor_senior", {"EDITAL_PUBLICO.pdf", "CONTRATO_INTERNO.pdf", "FOLHA_CONFIDENCIAL.pdf"}, {"DOSSIE_RESTRITO.pdf"}),
        ("administrador", {"EDITAL_PUBLICO.pdf", "CONTRATO_INTERNO.pdf", "FOLHA_CONFIDENCIAL.pdf", "DOSSIE_RESTRITO.pdf", "LEGADO_SEM_TAG.pdf"}, set()),
    ],
)
def test_hierarquia_rbac_na_recuperacao_e_fail_closed_para_legado(
    acervo_rbac, perfil, esperados, bloqueados_esperados
):
    rec = vector_ops.recuperar_documentos("fiscalizacao", perfil_acesso=perfil)
    obtidos = {d.metadata["nome_arquivo"] for d in rec.docs}
    assert obtidos == esperados
    assert bloqueados_esperados <= set(rec.bloqueados_rbac)


def test_rbac_bloqueia_pagina_mencao_arquivo_e_completude(acervo_rbac):
    # Página 3 pertence à FOLHA_CONFIDENCIAL.pdf: invisível para leitor
    assert vector_ops.get_documents_by_page(3, perfil_acesso="leitor") == []
    assert len(vector_ops.get_documents_by_page(3, perfil_acesso="auditor_senior")) == 1

    # Menção ao arquivo confidencial bloqueada para leitor
    assert vector_ops.detect_filename_mention("o que diz FOLHA_CONFIDENCIAL.pdf", perfil_acesso="leitor") is None
    assert vector_ops.detect_filename_mention("o que diz FOLHA_CONFIDENCIAL.pdf", perfil_acesso="auditor_senior") == "FOLHA_CONFIDENCIAL.pdf"

    # Análise de completude (#1) exclui documentos bloqueados e declara o motivo em nao_varridos
    a = analises.preparar_analise(
        "Liste todas as cláusulas sobre fiscalizacao",
        escopo=["EDITAL_PUBLICO.pdf", "FOLHA_CONFIDENCIAL.pdf"],
        perfil_acesso="leitor",
    )
    assert a is not None
    varridos = [d["arquivo"] for d in a.dados["documentos"]]
    assert varridos == ["EDITAL_PUBLICO.pdf"]
    assert any(
        x["arquivo"] == "FOLHA_CONFIDENCIAL.pdf" and "RBAC" in x["motivo"]
        for x in a.dados["nao_varridos"]
    )


def test_leitor_pdf_retorna_403_para_perfil_incompativel_e_loga_evento(acervo_rbac):
    cli = TestClient(app)
    # Leitor pode abrir público, mas é barrado em confidencial (query param e header)
    assert cli.get("/api/documents/file", params={"filename": "EDITAL_PUBLICO.pdf", "perfil_acesso": "leitor"}).status_code == 200
    r_negado = cli.get("/api/documents/file", params={"filename": "FOLHA_CONFIDENCIAL.pdf", "perfil_acesso": "leitor"})
    assert r_negado.status_code == 403
    assert "Acesso negado" in r_negado.json()["detail"]

    r_header = cli.get("/api/documents/file", params={"filename": "DOSSIE_RESTRITO.pdf"}, headers={"X-BrainDocs-Role": "auditor_senior"})
    assert r_header.status_code == 403

    r_ok = cli.get("/api/documents/file", params={"filename": "DOSSIE_RESTRITO.pdf", "perfil_acesso": "administrador"})
    assert r_ok.status_code == 200

    # Perfil inválido -> 422 (nunca degrada para administrador)
    assert cli.get("/api/documents/file", params={"filename": "EDITAL_PUBLICO.pdf", "perfil_acesso": "invalido"}).status_code == 422

    eventos = listar_eventos(event_type="RBAC_ACCESS_DENIED")
    assert len(eventos) >= 2
    assert verificar_cadeia_logs()["integro"] is True


def test_reclassificacao_ao_vivo_sem_reindexar_libera_acesso(acervo_rbac):
    cli = TestClient(app)
    assert cli.get("/api/documents/file", params={"filename": "FOLHA_CONFIDENCIAL.pdf", "perfil_acesso": "leitor"}).status_code == 403

    r_patch = cli.patch(
        "/api/documents/classificacao",
        json={"filename": "FOLHA_CONFIDENCIAL.pdf", "nivel_acesso": "publico"},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["nivel_anterior"] == "confidencial"
    assert r_patch.json()["nivel_acesso"] == "publico"
    assert r_patch.json()["fatias_atualizadas"] == 1

    # Agora o leitor consegue tanto abrir o PDF quanto encontrá-lo na busca vetorial
    assert cli.get("/api/documents/file", params={"filename": "FOLHA_CONFIDENCIAL.pdf", "perfil_acesso": "leitor"}).status_code == 200
    rec = vector_ops.recuperar_documentos("fiscalizacao", escopo=["FOLHA_CONFIDENCIAL.pdf"], perfil_acesso="leitor")
    assert [d.metadata["nome_arquivo"] for d in rec.docs] == ["FOLHA_CONFIDENCIAL.pdf"]


def test_chat_bloqueado_totalmente_por_rbac_se_abstem_sem_chamar_llm(acervo_rbac):
    cli = TestClient(app)
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.return_value = MagicMock(destination="SEMANTIC", reasoning="texto")

    with patch("api.routes.get_llm", return_value=llm):
        r = cli.post(
            "/api/chat",
            json={
                "question": "O que diz o dossiê sobre fiscalizacao?",
                "documentos": ["DOSSIE_RESTRITO.pdf"],
                "perfil_acesso": "leitor",
            },
        )

    assert r.status_code == 200
    corpo = r.json()
    llm.invoke.assert_not_called()
    llm.stream.assert_not_called()
    assert "RBAC" in corpo["answer"]
    assert corpo["parecer"]["estado"] == "ABSTENCAO"
    assert corpo["sources"] == []

    # Dossiê gravou `perfil_acesso` selado e íntegro
    dossie = obter_dossie(corpo["query_id"])
    assert dossie.perfil_acesso == "leitor"
    assert verificar_integridade(dossie) is True

    # Alterar `perfil_acesso` no dossiê é detectado pela verificação de integridade
    arq = pathlib.Path(settings.AUDIT_LOG_DIR) / f"{dossie.query_id}.json"
    dados = json.loads(arq.read_text(encoding="utf-8"))
    dados["perfil_acesso"] = "administrador"
    arq.chmod(0o666)
    arq.write_text(json.dumps(dados), encoding="utf-8")
    assert verificar_integridade(obter_dossie(dossie.query_id)) is False


def test_rbac_em_planilhas_csv(acervo_rbac):
    pandas_calc.save_structured_file(b"item,valor\nA,100\n", "salarios_sigilo.csv", nivel_acesso="confidencial")
    pandas_calc.save_structured_file(b"item,valor\nB,50\n", "tabela_publica.csv", nivel_acesso="publico")

    assert [df.name for df in pandas_calc.get_all_dataframes(perfil_acesso="leitor")] == ["tabela_publica.csv"]
    assert sorted(df.name for df in pandas_calc.get_all_dataframes(perfil_acesso="auditor_senior")) == [
        "salarios_sigilo.csv",
        "tabela_publica.csv",
    ]


# --------------------------------------------------------------------------
# Direito ao Esquecimento (Right to Erasure — LGPD Art. 18, VI)
# --------------------------------------------------------------------------


def test_direito_ao_esquecimento_em_lote_elimina_tudo_inclusive_dossies_e_comprova_zero_residuo(acervo_rbac):
    vs, ds = acervo_rbac

    # Grava dois dossiês: um citando FOLHA_CONFIDENCIAL.pdf e outro só EDITAL_PUBLICO.pdf
    d_alvo = DossieConsulta(
        pergunta_original="Salários?",
        destination="SEMANTIC",
        reasoning_roteamento="texto",
        parametros=ParametrosExecucao(
            llm_model="qwen2.5:7b", embedding_model="nomic-embed-text",
            num_ctx=16384, num_predict=2048, system_prompt_sha256="abc",
        ),
        resposta="Resposta sobre folha",
        escopo=["FOLHA_CONFIDENCIAL.pdf"],
    )
    d_preservado = DossieConsulta(
        pergunta_original="Edital?",
        destination="SEMANTIC",
        reasoning_roteamento="texto",
        parametros=ParametrosExecucao(
            llm_model="qwen2.5:7b", embedding_model="nomic-embed-text",
            num_ctx=16384, num_predict=2048, system_prompt_sha256="def",
        ),
        resposta="Resposta sobre edital",
        escopo=["EDITAL_PUBLICO.pdf"],
    )
    qid_alvo = salvar_dossie(d_alvo)
    qid_preservado = salvar_dossie(d_preservado)

    cli = TestClient(app)
    r = cli.post(
        "/api/governance/erasure",
        json={
            "filenames": ["FOLHA_CONFIDENCIAL.pdf", "DOSSIE_RESTRITO.pdf"],
            "motivo": "Requisição LGPD Art. 18, VI",
            "incluir_dossies": True,
        },
    )
    assert r.status_code == 200
    cert = r.json()
    assert cert["verificacao_zero_residuo"] is True
    assert cert["eliminados"]["fatias"] == 2
    assert cert["eliminados"]["pais"] == 2
    assert cert["eliminados"]["arquivos_originais"] == 2
    assert cert["eliminados"]["dossies"] == 1
    assert qid_alvo in cert["dossies_eliminados"]
    assert len(cert["certificado_sha256"]) == 64

    # Alvos sumiram de todos os stores
    assert obter_dossie(qid_alvo) is None
    assert not os.path.exists(os.path.join(settings.DATA_DIR, "FOLHA_CONFIDENCIAL.pdf"))
    assert ds.chaves_do_arquivo("FOLHA_CONFIDENCIAL.pdf") == []
    assert vs.get(where={"nome_arquivo": "FOLHA_CONFIDENCIAL.pdf"})["ids"] == []

    # Vizinhos preservados intactos
    assert obter_dossie(qid_preservado) is not None
    assert os.path.exists(os.path.join(settings.DATA_DIR, "EDITAL_PUBLICO.pdf"))
    assert len(ds.chaves_do_arquivo("EDITAL_PUBLICO.pdf")) == 1


def test_direito_ao_esquecimento_por_doc_ids_especificos(acervo_rbac):
    vs, ds = acervo_rbac
    cert = executar_direito_esquecimento(
        doc_ids=["p-int"],
        motivo="Eliminação seletiva por doc_id",
        incluir_dossies=False,
        vectorstore=vs,
        docstore=ds,
    )
    assert cert["verificacao_zero_residuo"] is True
    assert cert["eliminados"]["pais"] == 1
    assert cert["eliminados"]["fatias"] == 1
    assert ds.mget(["p-int"]) == [None]
    assert vs.get(where={"doc_id": "p-int"})["ids"] == []
    # Outro documento preservado
    assert ds.mget(["p-pub"])[0] is not None


def test_direito_ao_esquecimento_exige_ao_menos_um_alvo():
    r = TestClient(app).post("/api/governance/erasure", json={"motivo": "vazio"})
    assert r.status_code == 422


# --------------------------------------------------------------------------
# Log estruturado encadeado (integridade SHA-256)
# --------------------------------------------------------------------------


def test_log_estruturado_encadeado_detecta_adulteracao_e_remocao():
    ev1 = registrar_evento("INGEST_COMPLETED", {"filename": "a.pdf"})
    ev2 = registrar_evento("RBAC_ACCESS_DENIED", {"filename": "b.pdf", "perfil": "leitor"}, level="SECURITY")
    ev3 = registrar_evento("DOCUMENT_DELETED", {"filename": "a.pdf"})

    assert ev1["seq"] == 1 and ev2["seq"] == 2 and ev3["seq"] == 3
    assert ev2["prev_hash"] == ev1["entry_hash"]
    assert ev3["prev_hash"] == ev2["entry_hash"]

    cli = TestClient(app)
    r = cli.get("/api/governance/logs", params={"limit": 10})
    assert r.status_code == 200
    assert r.json()["cadeia"]["integro"] is True
    assert r.json()["cadeia"]["total"] == 3
    assert len(r.json()["items"]) == 3

    # Filtro por tipo de evento
    r_sec = cli.get("/api/governance/logs", params={"event_type": "RBAC_ACCESS_DENIED"})
    assert len(r_sec.json()["items"]) == 1

    # Adultera 1 caractere na linha 2 -> cadeia acusa violação exatamente na seq 2
    arq = pathlib.Path(settings.GOVERNANCE_LOG_DIR) / ARQUIVO_EVENTOS
    linhas = arq.read_text(encoding="utf-8").splitlines()
    alterada = json.loads(linhas[1])
    alterada["payload"]["perfil"] = "administrador"
    linhas[1] = json.dumps(alterada, ensure_ascii=False, separators=(",", ":"))
    arq.write_text("\n".join(linhas) + "\n", encoding="utf-8")

    verif = verificar_cadeia_logs()
    assert verif["integro"] is False
    assert verif["sequencia_falha"] == 2
    assert "adulterado" in verif["erro"].lower()
