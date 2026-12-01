"""
Testes automatizados do Módulo de Reprodutibilidade e Log de Auditoria (Etapa 2, Diferencial #3).
"""

import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from api.models import SourceItem
from core.config import settings
from data_processing.reproducibility import (
    DocumentoConsultado,
    DossieConsulta,
    EtapaExecucao,
    ParametrosExecucao,
    _calcular_sha256,
    construir_documento_consultado,
    exportar_dossie_markdown,
    listar_dossies,
    obter_dossie,
    reexecutar_consulta,
    salvar_dossie,
)
from ai_engine.parecer import SCHEMA_PARECER
from main import app
from tests.apoio import parecer_json, recuperacao

client = TestClient(app)


def test_calcular_sha256():
    texto = "Cláusula de rescisão contratual em 30 dias."
    sha1 = _calcular_sha256(texto)
    sha2 = _calcular_sha256(texto)
    assert sha1 == sha2
    assert len(sha1) == 64
    assert _calcular_sha256("outro texto") != sha1


def test_construir_documento_consultado():
    doc_mock = MagicMock()
    doc_mock.metadata = {
        "pagina_inicial": 2,
        "pagina_final": 5,
        "nome_arquivo": "edital.pdf",
    }
    src = SourceItem(
        content="Artigo 14. Da vigência do contrato e obrigações da contratada.",
        filename="edital.pdf",
        page=2,
    )

    doc_consultado = construir_documento_consultado(doc_mock, src)
    assert doc_consultado.filename == "edital.pdf"
    assert doc_consultado.pagina_inicial == 2
    assert doc_consultado.pagina_final == 5
    assert doc_consultado.page == 2
    assert doc_consultado.content_sha256 == _calcular_sha256(src.content)
    assert "Artigo 14" in doc_consultado.content_preview


def test_salvar_e_obter_dossie(tmp_path):
    parametros = ParametrosExecucao(
        llm_model="qwen2.5:7b",
        embedding_model="nomic-embed-text",
        temperature=0.0,
        num_ctx=16384,
        num_predict=1536,
        system_prompt_sha256="abc123sha",
    )
    doc = DocumentoConsultado(
        filename="contrato.pdf",
        page=1,
        pagina_inicial=1,
        pagina_final=2,
        content_sha256=_calcular_sha256("Conteúdo completo da cláusula de vigência."),
        content_preview="Trecho do contrato...",
        content="Conteúdo completo da cláusula de vigência.",
    )
    etapas = [
        EtapaExecucao(etapa="roteando", duracao_ms=120),
        EtapaExecucao(etapa="buscando", duracao_ms=45),
        EtapaExecucao(etapa="gerando", duracao_ms=850),
    ]

    dossie = DossieConsulta(
        pergunta_original="Qual o prazo de vigência?",
        historico=[{"role": "user", "content": "Olá"}],
        pergunta_condensada="Qual o prazo de vigência do contrato?",
        destination="SEMANTIC",
        reasoning_roteamento="Pergunta normativa sobre PDF",
        parametros=parametros,
        documentos_consultados=[doc],
        resposta="## Parecer\nO prazo de vigência é até 31/12/2025.",
        foi_cortada=False,
        etapas=etapas,
        tempo_total_ms=1015,
    )

    query_id = salvar_dossie(dossie)
    assert query_id == dossie.query_id

    # Recupera e confere dados
    recuperado = obter_dossie(query_id)
    assert recuperado is not None
    assert recuperado.query_id == query_id
    assert recuperado.pergunta_original == "Qual o prazo de vigência?"
    assert recuperado.destination == "SEMANTIC"
    assert recuperado.parametros.llm_model == "qwen2.5:7b"
    assert len(recuperado.documentos_consultados) == 1
    assert recuperado.documentos_consultados[0].filename == "contrato.pdf"
    assert recuperado.dossie_sha256 is not None
    assert len(recuperado.dossie_sha256) == 64


def test_listar_dossies():
    # Cria dois dossiês sintéticos
    for i in range(2):
        dossie = DossieConsulta(
            pergunta_original=f"Pergunta de auditoria {i}",
            destination="SEMANTIC",
            reasoning_roteamento="Teste listagem",
            parametros=ParametrosExecucao(
                llm_model="qwen2.5:7b",
                embedding_model="nomic-embed-text",
                temperature=0.0,
                num_ctx=16384,
                num_predict=1536,
                system_prompt_sha256="hash_sys",
            ),
            resposta=f"Resposta {i}",
        )
        salvar_dossie(dossie)

    lista = listar_dossies(limite=10, offset=0)
    assert len(lista) >= 2
    chaves = {"query_id", "timestamp_iso", "pergunta", "destination", "llm_model", "dossie_sha256"}
    assert chaves.issubset(set(lista[0].keys()))


def test_exportar_dossie_markdown():
    dossie = DossieConsulta(
        pergunta_original="Existe cláusula de confidencialidade?",
        destination="SEMANTIC",
        reasoning_roteamento="Análise documental",
        parametros=ParametrosExecucao(
            llm_model="qwen2.5:7b",
            embedding_model="nomic-embed-text",
            temperature=0.0,
            num_ctx=16384,
            num_predict=1536,
            system_prompt_sha256="sha_prompt_sys",
        ),
        documentos_consultados=[
            DocumentoConsultado(
                filename="acordo.pdf",
                page=3,
                pagina_inicial=3,
                pagina_final=3,
                content_sha256=_calcular_sha256("Cláusula 9 - As partes acordam em manter sigilo estrito."),
                content_preview="Cláusula 9 - Confidencialidade...",
                content="Cláusula 9 - As partes acordam em manter sigilo estrito.",
            )
        ],
        resposta="## Parecer\nSim, a Cláusula 9 estipula sigilo estrito.",
        tempo_total_ms=1200,
    )
    qid = salvar_dossie(dossie)

    md = exportar_dossie_markdown(qid)
    assert md is not None
    assert f"ID da Consulta:** `{qid}`" in md
    assert "Selo de Integridade (SHA-256 do Dossiê):" in md
    assert "acordo.pdf" in md
    assert "Cláusula 9 - Confidencialidade" in md
    assert "Sim, a Cláusula 9 estipula sigilo estrito." in md


def test_reexecutar_consulta_mesmo_contexto_determinismo_estrito():
    resposta_esperada = "## Parecer\nO prazo de vigência é até 31/12/2025."
    dossie = DossieConsulta(
        pergunta_original="Qual o prazo de vigência?",
        destination="SEMANTIC",
        reasoning_roteamento="Teste determinismo",
        parametros=ParametrosExecucao(
            llm_model="qwen2.5:7b",
            embedding_model="nomic-embed-text",
            temperature=0.0,
            num_ctx=16384,
            num_predict=1536,
            system_prompt_sha256="sha_p",
        ),
        documentos_consultados=[
            DocumentoConsultado(
                filename="contrato.pdf",
                page=2,
                pagina_inicial=2,
                pagina_final=2,
                content_sha256=_calcular_sha256("O presente contrato terá vigência até 31/12/2025."),
                content_preview="Vigência até 31/12/2025",
                content="O presente contrato terá vigência até 31/12/2025.",
            )
        ],
        system_prompt="PROMPT EXATO COM CONTEXTO",
        resposta=resposta_esperada,
    )
    qid = salvar_dossie(dossie)

    # Mock do LLM devolvendo resposta idêntica
    mock_llm = MagicMock()
    mock_res = MagicMock()
    mock_res.content = resposta_esperada
    mock_llm.invoke.return_value = mock_res

    relatorio = reexecutar_consulta(qid, modo="mesmo_contexto", llm=mock_llm)
    assert relatorio.query_id == qid
    assert relatorio.modo == "mesmo_contexto"
    assert relatorio.respostas_identicas is True
    assert relatorio.status_determinismo == "determinismo_estrito"
    assert relatorio.taxa_similaridade == 1.0
    assert relatorio.integridade_dossie_ok is True
    # mesmo_contexto reaproveita os trechos do dossiê: comparar fontes seria tautológico
    assert relatorio.fontes_alteradas is None
    # o modelo recebeu o prompt gravado, byte a byte
    enviado = mock_llm.invoke.call_args[0][0][0].content
    assert enviado == "PROMPT EXATO COM CONTEXTO"


def test_reexecutar_consulta_mesmo_contexto_divergencia():
    dossie = DossieConsulta(
        pergunta_original="Qual o prazo de vigência?",
        destination="SEMANTIC",
        reasoning_roteamento="Teste determinismo",
        parametros=ParametrosExecucao(
            llm_model="qwen2.5:7b",
            embedding_model="nomic-embed-text",
            temperature=0.0,
            num_ctx=16384,
            num_predict=1536,
            system_prompt_sha256="sha_p",
        ),
        documentos_consultados=[],
        system_prompt="PROMPT",
        resposta="Parecer original: vigência até dezembro de 2025.",
    )
    qid = salvar_dossie(dossie)

    mock_llm = MagicMock()
    mock_res = MagicMock()
    mock_res.content = "Parecer totalmente divergente: não há prazo estabelecido."
    mock_llm.invoke.return_value = mock_res

    relatorio = reexecutar_consulta(qid, modo="mesmo_contexto", llm=mock_llm)
    assert relatorio.respostas_identicas is False
    assert relatorio.status_determinismo == "divergencia_relevante"
    assert relatorio.taxa_similaridade < 0.90


def test_api_rotas_reprodutibilidade():
    # Salva um dossiê para testar as rotas HTTP
    dossie = DossieConsulta(
        pergunta_original="Pergunta HTTP test?",
        destination="SEMANTIC",
        reasoning_roteamento="Teste API",
        parametros=ParametrosExecucao(
            llm_model="qwen2.5:7b",
            embedding_model="nomic-embed-text",
            temperature=0.0,
            num_ctx=16384,
            num_predict=1536,
            system_prompt_sha256="sha_api",
        ),
        resposta="Resposta da API.",
    )
    qid = salvar_dossie(dossie)

    # 1. GET /api/reproducibility
    res_list = client.get("/api/reproducibility")
    assert res_list.status_code == 200
    dados_list = res_list.json()
    assert "items" in dados_list
    assert any(item["query_id"] == qid for item in dados_list["items"])

    # 2. GET /api/reproducibility/{query_id}
    res_get = client.get(f"/api/reproducibility/{qid}")
    assert res_get.status_code == 200
    dados_get = res_get.json()
    assert dados_get["query_id"] == qid
    assert dados_get["pergunta_original"] == "Pergunta HTTP test?"

    # 3. GET /api/reproducibility/inexistente -> 404
    res_404 = client.get("/api/reproducibility/inexistente-123")
    assert res_404.status_code == 404

    # 4. GET /api/reproducibility/{query_id}/export
    res_export = client.get(f"/api/reproducibility/{qid}/export")
    assert res_export.status_code == 200
    assert "Dossiê de Reprodutibilidade de Auditoria" in res_export.text
    assert qid in res_export.text


@patch("api.routes.get_llm")
@patch("api.routes.run_tabular_query")
def test_chat_salva_dossie_automaticamente(mock_pandas, mock_get_llm):
    mock_llm = MagicMock()
    mock_decision = MagicMock()
    mock_decision.destination = "TABULAR"
    mock_decision.reasoning = "Cálculo tabular"
    mock_structured = MagicMock()
    mock_structured.invoke.return_value = mock_decision
    mock_llm.with_structured_output.return_value = mock_structured
    mock_get_llm.return_value = mock_llm

    mock_pandas.return_value = {
        "answer": "Soma calculada: R$ 50.000,00",
        "logs": ["df.sum()"],
    }

    # Força get_all_dataframes a retornar algo para aceitar TABULAR
    with patch("api.routes.get_all_dataframes", return_value={"tabela": MagicMock()}):
        res = client.post("/api/chat", json={"question": "Qual o total da soma?"})
        assert res.status_code == 200
        dados = res.json()
        assert "query_id" in dados
        assert dados["query_id"] is not None
        assert "Soma calculada" in dados["answer"]

        # Confere que o dossiê foi persistido em disco
        dossie = obter_dossie(dados["query_id"])
        assert dossie is not None
        assert dossie.destination == "TABULAR"
        assert dossie.resposta == "Soma calculada: R$ 50.000,00"
        assert dossie.dossie_sha256 is not None


# --- Correções da revisão de 13/10/2026: integridade, imutabilidade, ID, reexecução fiel ---

import pathlib
import stat

from data_processing.reproducibility import (
    DossieJaExiste,
    ReexecucaoImpossivel,
    contar_dossies,
    verificar_integridade,
)

_PARAMS = dict(
    llm_model="qwen2.5:7b", embedding_model="nomic-embed-text",
    num_ctx=16384, num_predict=1536, system_prompt_sha256="sha_p",
)


def _dossie(**kw):
    base = dict(
        pergunta_original="Qual o prazo?", destination="SEMANTIC",
        reasoning_roteamento="r", parametros=ParametrosExecucao(**_PARAMS),
        resposta="Resposta original.",
    )
    base.update(kw)
    return DossieConsulta(**base)


def _adulterar(qid, **campos):
    arq = pathlib.Path(settings.AUDIT_LOG_DIR) / f"{qid}.json"
    arq.chmod(stat.S_IWRITE | stat.S_IREAD)
    dados = json.loads(arq.read_text(encoding="utf-8"))
    dados.update(campos)
    arq.write_text(json.dumps(dados), encoding="utf-8")


def test_dossie_gravado_e_integro_e_somente_leitura():
    qid = salvar_dossie(_dossie())
    d = obter_dossie(qid)
    assert verificar_integridade(d) is True
    arq = pathlib.Path(settings.AUDIT_LOG_DIR) / f"{qid}.json"
    assert not (arq.stat().st_mode & stat.S_IWRITE)


def test_nao_sobrescreve_dossie_existente():
    d = _dossie()
    salvar_dossie(d)
    with pytest.raises(DossieJaExiste):
        salvar_dossie(d.model_copy(update={"resposta": "REESCRITA"}))
    assert obter_dossie(d.query_id).resposta == "Resposta original."
    assert contar_dossies() == 1


def test_adulteracao_da_resposta_e_detectada():
    qid = salvar_dossie(_dossie())
    _adulterar(qid, resposta="ADULTERADA")
    assert verificar_integridade(obter_dossie(qid)) is False
    # GET informa; laudo avisa; reexecução recusa
    assert client.get(f"/api/reproducibility/{qid}").json()["integridade_ok"] is False
    assert "NÃO VERIFICÁVEL" in client.get(f"/api/reproducibility/{qid}/export").text
    assert client.post(f"/api/reproducibility/{qid}/reexecute").status_code == 409


def test_adulteracao_de_campo_fora_do_antigo_hash_e_detectada():
    # historico/etapas/pergunta_condensada não entravam no selo antigo
    qid = salvar_dossie(_dossie(historico=[{"role": "user", "content": "oi"}]))
    _adulterar(qid, historico=[{"role": "user", "content": "outra coisa"}])
    assert verificar_integridade(obter_dossie(qid)) is False


def test_adulteracao_do_texto_de_um_trecho_e_detectada():
    doc = construir_documento_consultado(
        MagicMock(metadata={}), SourceItem(content="texto verdadeiro", filename="a.pdf", page=1)
    )
    qid = salvar_dossie(_dossie(documentos_consultados=[doc]))
    d = obter_dossie(qid)
    d.documentos_consultados[0].content = "texto falso"
    assert verificar_integridade(d) is False


@pytest.mark.parametrize("ruim", ["..%5Csegredo", "..%5C..%5Csegredo", "nao-e-uuid", "1234"])
def test_query_id_fora_do_formato_uuid_e_404_sem_ler_disco(ruim):
    # um JSON válido fora da pasta de logs não pode ser lido por "..\"
    qid = salvar_dossie(_dossie())
    fonte = pathlib.Path(settings.AUDIT_LOG_DIR) / f"{qid}.json"
    (pathlib.Path(settings.AUDIT_LOG_DIR).parent / "segredo.json").write_text(
        fonte.read_text(encoding="utf-8"), encoding="utf-8"
    )
    for rota in ("", "/export"):
        assert client.get(f"/api/reproducibility/{ruim}{rota}").status_code == 404
    assert client.post(f"/api/reproducibility/{ruim}/reexecute").status_code == 404
    assert obter_dossie("..\\segredo") is None


def test_listagem_devolve_total_real_e_nao_o_da_pagina():
    for _ in range(3):
        salvar_dossie(_dossie())
    res = client.get("/api/reproducibility?limit=1").json()
    assert len(res["items"]) == 1
    assert res["total"] == 3


def test_reexecutar_inexistente_e_404():
    assert client.post("/api/reproducibility/00000000-0000-0000-0000-000000000000/reexecute").status_code == 404


def test_reexecucao_hybrid_reenvia_o_prompt_gravado_com_o_resultado_do_pandas():
    prompt = "PROMPT HIBRIDO\nResultado Pandas: soma=4"
    qid = salvar_dossie(_dossie(destination="HYBRID", system_prompt=prompt, resposta="x"))
    llm = MagicMock()
    llm.invoke.return_value = MagicMock(content="x")
    rel = reexecutar_consulta(qid, llm=llm)
    assert llm.invoke.call_args[0][0][0].content == prompt
    assert rel.fontes_alteradas is None


def test_reexecucao_mesmo_contexto_compara_o_hash_do_prompt():
    prompt = "PROMPT X"
    params = ParametrosExecucao(**{**_PARAMS, "system_prompt_sha256": _calcular_sha256(prompt)})
    qid = salvar_dossie(_dossie(system_prompt=prompt, parametros=params, resposta="ok"))
    llm = MagicMock()
    llm.invoke.return_value = MagicMock(content="ok")
    rel = reexecutar_consulta(qid, llm=llm)
    assert rel.prompt_identico is True
    assert rel.prompt_sha256_reexecutado == _calcular_sha256(prompt)


def test_reexecucao_sem_chamada_ao_modelo_em_mesmo_contexto_e_422():
    qid = salvar_dossie(_dossie(resposta="Nao encontrei informacoes relevantes nos documentos disponiveis."))
    with pytest.raises(ReexecucaoImpossivel):
        reexecutar_consulta(qid, llm=MagicMock())
    assert client.post(f"/api/reproducibility/{qid}/reexecute").status_code == 422


def test_reexecucao_tabular_reroda_o_agente_pandas_e_nao_o_llm_de_sintese():
    qid = salvar_dossie(_dossie(destination="TABULAR", resposta="Soma = 4"))
    llm = MagicMock()
    with patch("data_processing.pandas_calc.run_tabular_query", return_value={"answer": "Soma = 4", "logs": []}) as pandas:
        rel = reexecutar_consulta(qid, llm=llm)
    pandas.assert_called_once()
    llm.invoke.assert_not_called()
    assert rel.status_determinismo == "determinismo_estrito"
    assert rel.fontes_alteradas is None


def test_reexecucao_acervo_atual_detecta_mudanca_de_conteudo_pelo_hash_do_prompt():
    antigo = construir_documento_consultado(
        MagicMock(metadata={}), SourceItem(content="vigência até 2025", filename="a.pdf", page=1)
    )
    qid = salvar_dossie(_dossie(documentos_consultados=[antigo], system_prompt="P0", resposta="2025"))
    novo = MagicMock(page_content="vigência até 2030", metadata={"nome_arquivo": "a.pdf", "pagina": 1})
    llm = MagicMock()
    llm.invoke.return_value = MagicMock(content=parecer_json("2030"), response_metadata={})
    with patch("data_processing.vector_ops.recuperar_documentos", return_value=recuperacao(novo)):
        rel = reexecutar_consulta(qid, modo="acervo_atual", llm=llm)
    assert rel.prompt_identico is False
    assert rel.respostas_identicas is False
    assert rel.fontes_alteradas is False  # mesmo arquivo/página; o que mudou foi o conteúdo
    assert rel.prompt_sha256_reexecutado != rel.prompt_sha256_original
    # dossiê anterior à Etapa 3 (markdown livre) refeito pelo pipeline de hoje (JSON):
    # a diferença também é do sistema, e o relatório diz isso
    assert rel.formato_identico is False
    assert llm.invoke.call_args.kwargs["format"] == SCHEMA_PARECER


def test_dossie_anterior_a_etapa_3_continua_conferindo():
    """
    Os campos da Etapa 3 (resposta_bruta, parecer_estruturado, formato_saida) não
    existem nos dossiês gravados antes dela. Se entrassem no selo mesmo ausentes,
    TODO dossiê antigo passaria a "não confere" só porque o modelo ganhou campos.
    """
    qid = salvar_dossie(_dossie())
    arq = pathlib.Path(settings.AUDIT_LOG_DIR) / f"{qid}.json"
    dados = json.loads(arq.read_text(encoding="utf-8"))
    # `escopo` (REC-9) e `perfil_acesso` (Etapa 7) também são posteriores: um dossiê da época não os tinha.
    for campo in ("resposta_bruta", "parecer_estruturado", "escopo", "perfil_acesso"):
        dados.pop(campo)
    dados["parametros"].pop("formato_saida")
    # o JSON e o selo como a versão anterior gravava: o selo era o SHA-256 de
    # todos os campos que EXISTIAM, sem nenhuma menção aos campos novos
    corpo = {k: v for k, v in dados.items() if k != "dossie_sha256"}
    dados["dossie_sha256"] = _calcular_sha256(
        json.dumps(corpo, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
    arq.chmod(stat.S_IWRITE | stat.S_IREAD)
    arq.write_text(json.dumps(dados), encoding="utf-8")

    assert verificar_integridade(obter_dossie(qid))


def test_dossie_anterior_ao_escopo_por_auditoria_continua_conferindo():
    """
    Dossiê da Etapa 3 gravado antes do REC-9: parecer estruturado, JSON cru e
    esquema da saída presentes (como gravava a síntese em JSON), `escopo` ausente.
    O selo é calculado como a versão da Etapa 3 calculava: sobre todos os campos.
    """
    qid = salvar_dossie(_dossie(
        parametros=ParametrosExecucao(**_PARAMS, formato_saida=SCHEMA_PARECER),
        resposta_bruta='{"parecer": "x"}', parecer_estruturado={"estado": "ABSTENCAO"},
    ))
    arq = pathlib.Path(settings.AUDIT_LOG_DIR) / f"{qid}.json"
    dados = json.loads(arq.read_text(encoding="utf-8"))
    dados.pop("escopo")
    dados.pop("perfil_acesso")
    corpo = {k: v for k, v in dados.items() if k != "dossie_sha256"}
    dados["dossie_sha256"] = _calcular_sha256(
        json.dumps(corpo, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
    arq.chmod(stat.S_IWRITE | stat.S_IREAD)
    arq.write_text(json.dumps(dados), encoding="utf-8")

    dossie = obter_dossie(qid)
    assert dossie.escopo is None
    assert verificar_integridade(dossie)


@pytest.mark.parametrize("trocar", [None, ["OUTRO.pdf"], []])
def test_alterar_o_escopo_de_dossie_novo_e_detectado(trocar):
    """O recorte da auditoria é parte do que foi registrado: apagá-lo ou trocá-lo não passa."""
    qid = salvar_dossie(_dossie(escopo=["CONTRATO_045_2024.pdf", "EDITAL_PREGAO_12_2024.pdf"]))
    assert verificar_integridade(obter_dossie(qid))
    arq = pathlib.Path(settings.AUDIT_LOG_DIR) / f"{qid}.json"
    dados = json.loads(arq.read_text(encoding="utf-8"))
    dados["escopo"] = trocar
    arq.chmod(stat.S_IWRITE | stat.S_IREAD)
    arq.write_text(json.dumps(dados), encoding="utf-8")
    assert not verificar_integridade(obter_dossie(qid))


def test_apagar_campo_da_etapa_3_de_dossie_novo_e_detectado():
    qid = salvar_dossie(_dossie(resposta_bruta='{"parecer": "x"}', parecer_estruturado={"estado": "ABSTENCAO"}))
    assert verificar_integridade(obter_dossie(qid))
    arq = pathlib.Path(settings.AUDIT_LOG_DIR) / f"{qid}.json"
    dados = json.loads(arq.read_text(encoding="utf-8"))
    dados["parecer_estruturado"] = None
    arq.chmod(stat.S_IWRITE | stat.S_IREAD)
    arq.write_text(json.dumps(dados), encoding="utf-8")
    assert not verificar_integridade(obter_dossie(qid))


def test_abstencao_do_sistema_refeita_hoje_nao_e_tida_como_mudanca_do_sistema():
    # abstenção da Etapa 3 (sem chamar o modelo): não há esquema gravado, mas é
    # do pipeline de hoje — "O sistema mudou" seria falso
    qid = salvar_dossie(_dossie(resposta="ABSTENÇÃO", parecer_estruturado={"estado": "ABSTENCAO", "origem": "sistema"}))
    with patch("data_processing.vector_ops.recuperar_documentos", return_value=recuperacao()):
        rel = reexecutar_consulta(qid, modo="acervo_atual", llm=MagicMock())
    assert rel.formato_identico is True


def test_reexecucao_mesmo_contexto_de_dossie_estruturado_usa_o_esquema_gravado():
    esquema_gravado = {"type": "object", "properties": {"parecer": {"type": "string"}}}
    params = ParametrosExecucao(**{**_PARAMS, "formato_saida": esquema_gravado})
    trecho = construir_documento_consultado(
        MagicMock(metadata={"pagina_inicial": 1, "pagina_final": 1}),
        SourceItem(content="O contrato vigora até 31/12/2025.", filename="a.pdf", page=1),
    )
    qid = salvar_dossie(_dossie(system_prompt="P", parametros=params, documentos_consultados=[trecho],
                                resposta="x", resposta_bruta="{}", parecer_estruturado={}))
    llm = MagicMock()
    llm.invoke.return_value = MagicMock(
        content=parecer_json("Vigora até 31/12/2025.", base=[("a.pdf", 1, "O contrato vigora até 31/12/2025.", "prazo")]),
        response_metadata={},
    )
    rel = reexecutar_consulta(qid, modo="mesmo_contexto", llm=llm)
    assert llm.invoke.call_args.kwargs["format"] == esquema_gravado
    assert rel.formato_identico is True
    # a citação refeita é conferida contra o trecho gravado no dossiê
    assert "trecho conferido no documento" in rel.resposta_reexecutada


# --- Gravação nas rotas de chat ---

def _llm_roteando_para(destino):
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.return_value = MagicMock(
        destination=destino, reasoning="motivo"
    )
    return llm


def _ler_sse(texto):
    return [json.loads(l[6:]) for l in texto.split("\n\n") if l.startswith("data: ")]


@patch("api.routes.get_all_dataframes", return_value={"t": MagicMock()})
@patch("api.routes.run_tabular_query", return_value={"answer": "Soma = 4", "logs": ["df.sum()"]})
@patch("api.routes.get_llm")
def test_chat_stream_tabular_salva_dossie_e_emite_query_id(get_llm, _pandas, _dfs):
    get_llm.return_value = _llm_roteando_para("TABULAR")
    res = client.post("/api/chat/stream", json={"question": "Qual a soma?"})
    done = [e for e in _ler_sse(res.text) if e["type"] == "done"][0]
    assert done["query_id"]
    d = obter_dossie(done["query_id"])
    assert d.destination == "TABULAR" and d.resposta == "Soma = 4"
    assert verificar_integridade(d)


@patch("api.routes.get_hybrid_system_prompt", return_value="PROMPT HIBRIDO FINAL")
@patch("api.routes.get_condensed_question", return_value="busca")
@patch("api.routes.run_tabular_query", return_value={"answer": "soma=4", "logs": []})
@patch("api.routes.recuperar_documentos")
@patch("api.routes.get_llm")
def test_chat_stream_hibrido_grava_prompt_exato_resposta_e_trechos(get_llm, retrieve, _pandas, _cond, _prompt):
    llm = _llm_roteando_para("HYBRID")
    bruto = parecer_json("Há sigilo.", base=[("acordo.pdf", 3, "Cláusula 9 sigilo", "cláusula")])
    meio = len(bruto) // 2
    llm.stream.return_value = [
        MagicMock(content=bruto[:meio], response_metadata={}),
        MagicMock(content=bruto[meio:], response_metadata={"done_reason": "stop"}),
    ]
    get_llm.return_value = llm
    retrieve.return_value = recuperacao(
        MagicMock(page_content="Cláusula 9 sigilo", metadata={"nome_arquivo": "acordo.pdf", "pagina": 3})
    )
    res = client.post("/api/chat/stream", json={"question": "Há sigilo?"})
    done = [e for e in _ler_sse(res.text) if e["type"] == "done"][0]
    d = obter_dossie(done["query_id"])
    # o dossiê guarda o markdown que a tela mostrou E o JSON que o modelo gerou
    assert d.resposta == done["answer"]
    assert "Há sigilo." in d.resposta
    assert d.resposta_bruta == bruto
    assert d.parecer_estruturado == done["parecer"]
    assert d.parametros.formato_saida == SCHEMA_PARECER
    assert llm.stream.call_args.kwargs["format"] == SCHEMA_PARECER
    assert d.system_prompt == "PROMPT HIBRIDO FINAL"
    assert d.parametros.system_prompt_sha256 == _calcular_sha256("PROMPT HIBRIDO FINAL")
    assert d.documentos_consultados[0].filename == "acordo.pdf"
    assert d.documentos_consultados[0].content == "Cláusula 9 sigilo"
    assert verificar_integridade(d)


@patch("api.routes.get_all_dataframes", return_value={"t": MagicMock()})
@patch("api.routes.run_tabular_query", return_value={"answer": "Soma = 4", "logs": []})
@patch("api.routes.salvar_dossie", side_effect=OSError("disco cheio"))
@patch("api.routes.get_llm")
def test_falha_ao_gravar_dossie_nao_derruba_a_resposta(get_llm, _salvar, _pandas, _dfs):
    get_llm.return_value = _llm_roteando_para("TABULAR")
    res = client.post("/api/chat", json={"question": "Qual a soma?"})
    assert res.status_code == 200
    assert res.json()["answer"] == "Soma = 4"
    assert res.json()["query_id"] is None
    stream = client.post("/api/chat/stream", json={"question": "Qual a soma?"})
    done = [e for e in _ler_sse(stream.text) if e["type"] == "done"][0]
    assert done["query_id"] is None
