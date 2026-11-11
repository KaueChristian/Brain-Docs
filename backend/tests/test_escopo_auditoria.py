"""
REC-9: cada auditoria consulta só os próprios documentos.

Antes, a busca usava o índice inteiro, de todas as auditorias. Visto em
11/11/2026: a auditoria "Teste" listava o contrato, o edital e a resolução, e as
respostas citavam o `Brain-Docs - Artefatos.pdf`, importado em 08/10 por uma
auditoria que nem existe mais (excluir uma auditoria não tira os documentos dela
do índice). O agente de cálculo, do mesmo jeito, lia toda planilha da pasta.

O que precisa valer:
- com o recorte, nenhum documento de fora entra: nem pela busca densa (o filtro
  vai na consulta ao Chroma, não depois), nem pela BM25, nem pelo filtro de
  página, nem pela menção a arquivo;
- a pergunta que cita pelo nome um arquivo de FORA não pega a página N de outro;
- auditoria sem documentos se abstém sem rotear nem buscar;
- o recorte vai para o dossiê, e a reexecução usa o mesmo;
- sem recorte (cliente antigo, ferramentas de medição), o índice inteiro, como antes.
"""
import json
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from core.config import settings
from data_processing import pandas_calc, vector_ops
from data_processing.reproducibility import obter_dossie, reexecutar_consulta
from data_processing.vector_ops import PersistentDocStore, detect_filename_mention
from main import app
from tests.apoio import parecer_json, recuperacao

CONTRATO = "CONTRATO_045_2024.pdf"
EDITAL = "EDITAL_PREGAO_12_2024.pdf"
ARTEFATOS = "Brain-Docs - Artefatos.pdf"
DIDATICO = "documento.pdf"


class EmbeddingsPorPalavra(Embeddings):
    """Vetor = presença de cada palavra-chave: semelhança controlada pelo teste."""
    CHAVES = ["vigencia", "contrato", "fiscalizacao", "papeis", "bolo"]

    def _vetor(self, texto):
        t = vector_ops._normalize_str(texto)
        v = [1.0 if c in t else 0.0 for c in self.CHAVES]
        return v if any(v) else [0.0, 0.0, 0.0, 0.0, 0.1]

    def embed_documents(self, texts):
        return [self._vetor(t) for t in texts]

    def embed_query(self, text):
        return self._vetor(text)


@pytest.fixture
def acervo(tmp_path, monkeypatch):
    """Um índice com documentos de duas "auditorias", como o índice real de 11/11."""
    vs = Chroma(
        collection_name="teste_escopo",
        embedding_function=EmbeddingsPorPalavra(),
        persist_directory=str(tmp_path / "chroma"),
        collection_metadata={"hnsw:space": "cosine"},
    )
    ds = PersistentDocStore(str(tmp_path / "parents"))
    monkeypatch.setattr(vector_ops, "get_vector_store", lambda: vs)
    monkeypatch.setattr(vector_ops, "_store", ds)
    monkeypatch.setattr(settings, "INGEST_JOURNAL_DIR", str(tmp_path / "journal"))

    def indexar(pid, nome, texto, paginas="1"):
        ds.mset([(pid, Document(page_content=texto, metadata={
            "nome_arquivo": nome, "paginas": paginas,
            "pagina_inicial": int(paginas.split(",")[0]), "pagina_final": int(paginas.split(",")[-1]),
        }))])
        vs.add_documents([Document(page_content=texto, metadata={"nome_arquivo": nome, "doc_id": pid})], ids=[f"{pid}-f"])

    indexar("c", CONTRATO, "Contrato 045/2024, cláusula terceira: a vigência do contrato vai até 31/12/2025.", "1,2")
    indexar("e", EDITAL, "Edital do pregão 12/2024, art. 30: a fiscalização será exercida pela Administração.", "7")
    # O documento-distrator: repete perguntas do gabarito, palavra por palavra.
    indexar("a", ARTEFATOS, "Pergunta do gabarito: qual é o prazo de vigência do contrato 045/2024 "
                            "e quem faz a fiscalização?", "38")
    indexar("d", DIDATICO, "Material didático: papéis de trabalho e documentação da auditoria.", "7")
    vector_ops.invalidate_bm25_cache()
    yield vs, ds
    vector_ops.invalidate_bm25_cache()


def _arquivos(docs):
    return sorted({d.metadata["nome_arquivo"] for d in docs})


# ---------------------------------------------------------------- busca


def test_sem_recorte_o_distrator_de_outra_auditoria_entra(acervo):
    """O defeito, reproduzido: sem recorte, o índice inteiro responde."""
    rec = vector_ops.recuperar_documentos("Qual a vigência do contrato 045/2024?")
    assert ARTEFATOS in _arquivos(rec.docs)
    assert rec.escopo is None


def test_com_recorte_so_entram_documentos_da_auditoria(acervo):
    rec = vector_ops.recuperar_documentos("Qual a vigência do contrato 045/2024?", escopo=[CONTRATO, EDITAL])
    assert _arquivos(rec.docs) == [CONTRATO]
    # o distrator nem é avaliado: não aparece entre os candidatos do dossiê
    assert {c.resumo()["arquivo"] for c in rec.candidatos} <= {CONTRATO, EDITAL}
    assert rec.resumo()["escopo"] == [CONTRATO, EDITAL]


def test_busca_densa_filtra_na_consulta_ao_chroma(acervo):
    """Filtrar depois deixaria os filhos mais próximos serem de outra auditoria."""
    vs, _ = acervo
    original = vs.similarity_search_by_vector_with_relevance_scores
    espiao = MagicMock(side_effect=original)
    with patch.object(vs, "similarity_search_by_vector_with_relevance_scores", espiao):
        vector_ops.recuperar_documentos("Qual a vigência do contrato 045/2024?", escopo=[CONTRATO])
    primeira = espiao.call_args_list[0]
    assert primeira.kwargs["filter"] == {"nome_arquivo": {"$in": [CONTRATO]}}


def test_busca_densa_com_poucos_filhos_ainda_acha_o_documento_da_auditoria(acervo, monkeypatch):
    """
    Com UM filho só no conjunto, o mais próximo do índice inteiro é o distrator
    (ele tem as três palavras da pergunta; o contrato, duas). Filtrando depois da
    consulta, o conjunto viria só com ele, e o contrato nem seria candidato.
    """
    monkeypatch.setattr(settings, "RELEVANCE_CHILD_POOL", 1)
    monkeypatch.setattr(vector_ops, "_busca_lexica", lambda *a, **k: {})  # só a densa
    rec = vector_ops.recuperar_documentos("vigência contrato fiscalização", escopo=[CONTRATO])
    assert {c.resumo()["arquivo"] for c in rec.candidatos} == {CONTRATO}


def test_bm25_nao_traz_documento_de_fora(acervo, monkeypatch):
    monkeypatch.setattr(vector_ops, "_busca_densa", lambda *a, **k: ({}, None))  # só a BM25
    rec = vector_ops.recuperar_documentos("vigência contrato 045/2024", escopo=[CONTRATO])
    assert {c.resumo()["arquivo"] for c in rec.candidatos} == {CONTRATO}


def test_pagina_pedida_respeita_o_recorte(acervo):
    sem = vector_ops.recuperar_documentos("o que diz a página 7?")
    assert DIDATICO in _arquivos(sem.docs)
    com = vector_ops.recuperar_documentos("o que diz a página 7?", escopo=[CONTRATO, EDITAL])
    assert DIDATICO not in _arquivos(com.docs)
    assert _arquivos([c.doc for c in com.candidatos if c.por_pagina]) == [EDITAL]


def test_arquivo_citado_de_fora_nao_vira_a_pagina_de_outro(acervo):
    """"página 7 do documento.pdf" numa auditoria sem ele: a página 7 do EDITAL não é a pedida."""
    rec = vector_ops.recuperar_documentos("o que diz a página 7 do documento.pdf?", escopo=[CONTRATO, EDITAL])
    assert rec.arquivo_fora_do_escopo == DIDATICO
    assert not any(c.por_pagina for c in rec.candidatos)
    assert DIDATICO not in _arquivos(rec.docs)


def test_mencao_a_arquivo_so_dentro_do_recorte(acervo):
    assert detect_filename_mention("página 2 do contrato 045/2024") == CONTRATO
    assert detect_filename_mention("página 2 do contrato 045/2024", escopo={EDITAL}) is None
    assert detect_filename_mention("página 2 do contrato 045/2024", escopo={CONTRATO, EDITAL}) == CONTRATO


def test_recorte_vazio_nao_busca_nada(acervo):
    vs, _ = acervo
    with patch.object(vs.embeddings, "embed_query", side_effect=AssertionError("não devia buscar")):
        rec = vector_ops.recuperar_documentos("Qual a vigência do contrato 045/2024?", escopo=[])
    assert rec.abstencao and rec.candidatos == [] and rec.escopo == []


# ---------------------------------------------------------------- planilhas


@pytest.fixture
def planilhas():
    import os
    os.makedirs(settings.STRUCTURED_DATA_DIR, exist_ok=True)
    pd.DataFrame({"valor": [100, 250]}).to_csv(os.path.join(settings.STRUCTURED_DATA_DIR, "despesas.csv"), index=False)
    pd.DataFrame({"valor": [7]}).to_csv(os.path.join(settings.STRUCTURED_DATA_DIR, "outra_auditoria.csv"), index=False)


def test_agente_de_calculo_le_so_as_planilhas_da_auditoria(planilhas):
    assert sorted(df.name for df in pandas_calc.get_all_dataframes()) == ["despesas.csv", "outra_auditoria.csv"]
    assert [df.name for df in pandas_calc.get_all_dataframes({"despesas.csv", CONTRATO})] == ["despesas.csv"]
    assert pandas_calc.get_all_dataframes(set()) == []


def test_roteador_nao_manda_para_planilha_que_nao_e_da_auditoria(planilhas):
    from api.routes import rotear_pergunta
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.return_value = MagicMock(destination="TABULAR", reasoning="soma")
    destino, motivo = rotear_pergunta("Qual a soma da coluna valor?", [], llm, {CONTRATO})
    assert destino == "SEMANTIC" and "sem planilhas" in motivo
    destino, _ = rotear_pergunta("Qual a soma da coluna valor?", [], llm, {"despesas.csv"})
    assert destino == "TABULAR"


# ---------------------------------------------------------------- rotas e dossiê


def _llm_semantico(json_saida):
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.return_value = MagicMock(destination="SEMANTIC", reasoning="texto")
    llm.invoke.return_value = MagicMock(content=json_saida, response_metadata={})
    llm.stream.return_value = iter([MagicMock(content=json_saida, response_metadata={"done_reason": "stop"})])
    return llm


def _ler_sse(texto):
    return [json.loads(l[6:]) for l in texto.split("\n\n") if l.startswith("data: ")]


@pytest.mark.parametrize("rota", ["/api/chat", "/api/chat/stream"])
def test_rota_busca_so_no_recorte_e_grava_no_dossie(rota):
    doc = MagicMock(page_content="--- [Documento: CONTRATO_045_2024.pdf | Página: 2] ---\nvigência até 31/12/2025",
                    metadata={"nome_arquivo": CONTRATO, "pagina": 2, "pagina_inicial": 2, "pagina_final": 2})
    llm = _llm_semantico(parecer_json("Até 31/12/2025."))
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.get_condensed_question", return_value="vigência"), \
         patch("api.routes.recuperar_documentos", return_value=recuperacao(doc)) as busca:
        res = TestClient(app).post(rota, json={"question": "Qual a vigência?", "documentos": [CONTRATO, EDITAL]})
    assert busca.call_args.kwargs["escopo"] == {CONTRATO, EDITAL}
    query_id = res.json()["query_id"] if rota == "/api/chat" else _ler_sse(res.text)[-1]["query_id"]
    assert obter_dossie(query_id).escopo == [CONTRATO, EDITAL]


def test_cliente_que_nao_informa_a_auditoria_usa_o_indice_inteiro():
    llm = _llm_semantico(parecer_json("x"))
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.get_condensed_question", return_value="q"), \
         patch("api.routes.recuperar_documentos", return_value=recuperacao()) as busca:
        dados = TestClient(app).post("/api/chat", json={"question": "Qual a vigência?"}).json()
    assert busca.call_args.kwargs["escopo"] is None
    assert obter_dossie(dados["query_id"]).escopo is None


@pytest.mark.parametrize("rota", ["/api/chat", "/api/chat/stream"])
def test_auditoria_sem_documentos_se_abstem_sem_rotear_nem_buscar(rota):
    llm = _llm_semantico(parecer_json("x"))
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.recuperar_documentos") as busca:
        res = TestClient(app).post(rota, json={"question": "O contrato cita a Lei 9.999/2099?", "documentos": []})
    busca.assert_not_called()
    llm.with_structured_output.assert_not_called()
    llm.invoke.assert_not_called()
    llm.stream.assert_not_called()
    final = res.json() if rota == "/api/chat" else _ler_sse(res.text)[-1]
    assert "não tem documentos importados" in final["answer"] and "ABSTENÇÃO" in final["answer"]
    assert final["parecer"]["estado"] == "ABSTENCAO" and final["parecer"]["origem"] == "sistema"
    # a norma citada continua sendo achado de auditoria
    assert final["parecer"]["desvios_materiais"][0]["tipo"] == "CITACAO_INEXISTENTE"
    dossie = obter_dossie(final["query_id"])
    assert dossie.escopo == [] and "sem documentos" in dossie.reasoning_roteamento


def test_reexecucao_usa_o_recorte_gravado():
    doc = MagicMock(page_content="vigência até 31/12/2025", metadata={"nome_arquivo": CONTRATO, "pagina": 2})
    llm = _llm_semantico(parecer_json("Até 31/12/2025."))
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.get_condensed_question", return_value="vigência"), \
         patch("api.routes.recuperar_documentos", return_value=recuperacao(doc)):
        qid = TestClient(app).post("/api/chat", json={"question": "Qual a vigência?", "documentos": [CONTRATO]}).json()["query_id"]
    with patch("data_processing.vector_ops.recuperar_documentos", return_value=recuperacao(doc)) as busca:
        reexecutar_consulta(qid, modo="acervo_atual", llm=llm)
    assert busca.call_args.kwargs["escopo"] == {CONTRATO}


def test_reexecucao_de_auditoria_vazia_refaz_a_mesma_abstencao():
    qid = TestClient(app).post("/api/chat", json={"question": "Qual a vigência?", "documentos": []}).json()["query_id"]
    with patch("data_processing.vector_ops.recuperar_documentos") as busca:
        rel = reexecutar_consulta(qid, modo="acervo_atual", llm=MagicMock())
    busca.assert_not_called()
    assert rel.respostas_identicas and rel.prompt_identico and rel.fontes_alteradas is False
