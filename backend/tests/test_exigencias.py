"""
Diferencial #5, a metade que faltava — o que a referência exige e o examinado
não evidencia.

O que precisa valer:
- a lista de exigências é do código: toda frase de obrigação do documento de
  referência, uma por frase, sem repetir o texto que o edital copia em vinte
  artigos; com tema, só as do tema; acima do limite, as que sobram são ditas;
- "evidenciada" só com trecho localizado num documento EXAMINADO; o trecho
  inventado e a cópia da própria exigência não contam;
- "não evidenciada" vira desvio do sistema com o trecho da exigência
  localizado no documento de referência (o leitor destaca);
- id que o modelo não avaliou não vira conclusão nenhuma, e é dito;
- sem referência, ou com várias e nenhuma citada, o sistema pede, sem chamar
  o modelo; a escolha de papel do auditor vale;
- o esquema da saída pede uma avaliação por id, o dossiê grava esse esquema e
  a reexecução no mesmo contexto refaz a mesma conferência.
"""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from ai_engine import analises
from ai_engine.parecer import Rascunho
from data_processing.exigencias import avaliacoes_do_modelo, levantar_exigencias, pede_exigencias, tema_das_exigencias
from data_processing.reproducibility import obter_dossie, reexecutar_consulta
from data_processing.unidades import unidades_do_arquivo
from main import app
from tests.apoio_analises import (
    ANTIGA, CONTRATO, EDITAL, MODELO, NOVA, RELATORIO, eventos_sse, llm_falso, montar_indice, saida_modelo,
)

TODOS = [EDITAL, CONTRATO, ANTIGA, NOVA, MODELO, RELATORIO]
PERGUNTA = "O relatório de auditoria 2024 atende às exigências do modelo de relatório?"

# Gabarito do corpus: o relatório evidencia E1, E2, E5, E6, E7 e não evidencia
# E3 (independência), E4 (principais assuntos) e E8 (registro no CRC).
EVIDENCIAS = {
    "E1": (1, "Em nossa opinião, as demonstrações contábeis apresentam adequadamente, em todos os aspectos relevantes, a posição patrimonial e financeira da entidade."),
    "E2": (1, "Nossa auditoria foi conduzida de acordo com as normas brasileiras e internacionais de auditoria."),
    "E5": (1, "A administração é responsável pela elaboração e adequada apresentação das demonstrações contábeis"),
    "E6": (2, "Nosso objetivo é obter segurança razoável de que as demonstrações contábeis, tomadas em conjunto, estão livres de distorção relevante"),
    "E7": (2, "Contagem, 28 de fevereiro de 2025. Auditores Associados Ltda. Auditor responsável: João da Silva, contador."),
}


def _avaliacoes(**trocas):
    saida = []
    for n in range(1, 9):
        eid = f"E{n}"
        if eid in EVIDENCIAS:
            pagina, trecho = EVIDENCIAS[eid]
            item = {"id": eid, "situacao": "EVIDENCIADA", "arquivo": RELATORIO, "pagina": pagina,
                    "trecho_citado": trecho, "justificativa": "o relatório diz isso"}
        else:
            item = {"id": eid, "situacao": "NAO_EVIDENCIADA", "arquivo": "", "pagina": 0, "trecho_citado": "",
                    "justificativa": "o relatório não traz isso"}
        item.update(trocas.get(eid, {}))
        if trocas.get(eid) is not None or eid not in trocas:
            saida.append(item)
    return [x for x in saida if not trocas.get(x["id"], {}).get("_omitir")]


def _consultar(llm, pergunta=PERGUNTA, documentos=TODOS, rota="/api/chat", papeis=None):
    corpo = {"question": pergunta, "documentos": documentos}
    if papeis:
        corpo["papeis"] = papeis
    with patch("api.routes.get_llm", return_value=llm):
        r = TestClient(app).post(rota, json=corpo)
    return r.json() if rota == "/api/chat" else eventos_sse(r.text)[-1]


def _do_sistema(p):
    return [d for d in p["desvios_materiais"] if d["tipo"] == "EXIGENCIA_NAO_EVIDENCIADA"]


# ---------------------------------------------------------------- o pedido


@pytest.mark.parametrize("pergunta", [
    PERGUNTA,
    "Quais exigências do edital não estão evidenciadas no contrato 045/2024?",
    "O contrato cumpre os requisitos do edital?",
    "Verifique a conformidade do relatório com o modelo.",
    "O que o modelo exige e não consta no relatório?",
])
def test_pede_exigencias(pergunta):
    assert pede_exigencias(pergunta)


@pytest.mark.parametrize("pergunta", [
    "Qual é o prazo de vigência do contrato 045/2024?",
    "Quais Normas Brasileiras de Contabilidade o edital do pregão eletrônico 12/2024 exige que sejam observadas?",
    "A Resolução CFC nº 1.203/2009 ainda está em vigor?",
    "Qual percentual de garantia de execução o contrato 045/2024 exige?",
])
def test_pergunta_comum_nao_pede_exigencias(pergunta):
    assert not pede_exigencias(pergunta)


# ---------------------------------------------------------------- a lista de exigências


def test_uma_exigencia_por_frase_de_obrigacao(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [MODELO])
    es = levantar_exigencias({MODELO: unidades_do_arquivo(MODELO)})
    assert [e.id for e in es] == [f"E{n}" for n in range(1, 9)]
    assert es[2].texto.startswith("O relatório deve declarar que o auditor é independente")
    assert es[2].unidade.rotulo == "2. BASE PARA OPINIÃO" and es[1].unidade is es[2].unidade
    # o título da seção não entra no texto da exigência; a introdução sem "deve" não é exigência
    assert es[0].texto.startswith("O relatório deve expressar") and not any("Documento-modelo" in e.texto for e in es)


def test_texto_repetido_em_varios_artigos_e_uma_exigencia(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [EDITAL])
    es = levantar_exigencias({EDITAL: unidades_do_arquivo(EDITAL)})
    fiscal = [e for e in es if "competirá anotar" in e.texto]
    assert len(fiscal) == 1 and fiscal[0].unidade.rotulo == "Art. 6º" and len(fiscal[0].repeticoes) == 19
    assert not any("entra em vigor" in e.texto for e in es)


def test_tema_restringe_as_exigencias(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [MODELO])
    tema = tema_das_exigencias("O relatório atende às exigências do modelo sobre a assinatura?")
    es = levantar_exigencias({MODELO: unidades_do_arquivo(MODELO)}, tema)
    assert [e.unidade.rotulo for e in es] == ["6. ASSINATURA", "6. ASSINATURA"]


def test_avaliacoes_do_modelo_ignoram_lixo_e_repeticao():
    a = avaliacoes_do_modelo([{"id": "e1", "situacao": "evidenciada"}, {"id": "E1", "situacao": "NAO_EVIDENCIADA"},
                              "lixo", {"id": "E2", "situacao": "TALVEZ", "pagina": "x"}])
    assert a["E1"]["situacao"] == "EVIDENCIADA" and a["E2"]["situacao"] == "" and a["E2"]["pagina"] == 0


# ---------------------------------------------------------------- a conferência


def test_gabarito_tres_exigencias_nao_evidenciadas_com_o_trecho_da_exigencia(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    r = _consultar(llm_falso(saida_modelo("Cinco de oito exigências evidenciadas.", avaliacoes=_avaliacoes())))
    p = r["parecer"]
    itens = {it["id"]: it["resultado"]["situacao"] for it in p["analise"]["itens"]}
    assert itens == {"E1": "evidenciada", "E2": "evidenciada", "E3": "nao_evidenciada", "E4": "nao_evidenciada",
                     "E5": "evidenciada", "E6": "evidenciada", "E7": "evidenciada", "E8": "nao_evidenciada"}
    achados = _do_sistema(p)
    assert len(achados) == 3 and all(d["origem"] == "sistema" and d["arquivo"] == MODELO for d in achados)
    assert all(d["verificacao"]["situacao"] == "conferido" for d in achados)
    assert "independente" in achados[0]["trecho_citado"] and "CRC" in achados[2]["trecho_citado"]
    assert "Nenhum trecho de RELATORIO_AUDITORIA_2024.pdf evidencia o cumprimento" in achados[0]["descricao"]
    assert p["analise"]["contagem"] == {"evidenciada": 5, "nao_evidenciada": 3, "evidencia_nao_localizada": 0,
                                        "nao_aplicavel": 0, "nao_avaliada": 0}
    md = r["answer"]
    assert "**Exigência não evidenciada:**" in md and "## Exigências verificadas" in md
    assert "5 evidenciada(s), 3 não evidenciada(s)" in md


def test_evidencia_inventada_ou_copiada_da_exigencia_nao_conta(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    trocas = {
        # o modelo inventa a frase da independência
        "E3": {"situacao": "EVIDENCIADA", "arquivo": RELATORIO, "pagina": 1,
               "trecho_citado": "Somos independentes em relação à entidade, de acordo com o Código de Ética."},
        # e "evidencia" o CRC com o texto da própria exigência, que está no MODELO
        "E8": {"situacao": "EVIDENCIADA", "arquivo": MODELO, "pagina": 2,
               "trecho_citado": "O relatório deve indicar o número de registro do auditor responsável no Conselho Regional de Contabilidade (CRC)."},
    }
    p = _consultar(llm_falso(saida_modelo(avaliacoes=_avaliacoes(**trocas))))["parecer"]
    res = {it["id"]: it["resultado"]["situacao"] for it in p["analise"]["itens"]}
    assert res["E3"] == res["E8"] == "evidencia_nao_localizada"
    assert len(_do_sistema(p)) == 3
    assert any("dada por evidenciada" in a or "dadas por evidenciada" in a for a in p["ajustes"])


def test_exigencia_que_o_modelo_nao_avaliou_nao_vira_conclusao(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    p = _consultar(llm_falso(saida_modelo(avaliacoes=_avaliacoes(E4={"_omitir": True}))))["parecer"]
    e4 = next(it for it in p["analise"]["itens"] if it["id"] == "E4")
    assert e4["resultado"]["situacao"] == "nao_avaliada"
    assert len(_do_sistema(p)) == 2
    assert any("não avaliou 1 exigência" in a for a in p["ajustes"])


def test_lacuna_repetida_pelo_modelo_e_substituida(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    saida = saida_modelo(avaliacoes=_avaliacoes(), desvios=[
        ("LACUNA", "O relatório não declara a independência do auditor.", "", 0, ""),
        ("NAO_CONFORMIDADE", "Assinatura sem CRC.", RELATORIO, 2, "Auditor responsável: João da Silva, contador."),
    ])
    p = _consultar(llm_falso(saida))["parecer"]
    tipos = [d["tipo"] for d in p["desvios_materiais"]]
    assert "LACUNA" not in tipos and tipos.count("NAO_CONFORMIDADE") == 1 and tipos.count("EXIGENCIA_NAO_EVIDENCIADA") == 3


# ---------------------------------------------------------------- quem é a referência


def test_varias_referencias_e_nenhuma_citada_o_sistema_pergunta(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [EDITAL, CONTRATO, ANTIGA])
    llm = llm_falso(saida_modelo())
    p = _consultar(llm, "O contrato atende às exigências?", [EDITAL, CONTRATO, ANTIGA])["parecer"]
    assert not llm.invoke.called and p["estado"] == "ABSTENCAO" and "mais de um documento de referência" in p["parecer"]


def test_sem_referencia_o_sistema_diz_os_papeis(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [CONTRATO, RELATORIO])
    p = _consultar(llm_falso(saida_modelo()), "O relatório de auditoria 2024 cumpre as exigências?", [CONTRATO, RELATORIO])["parecer"]
    assert "Nenhum documento desta auditoria tem o papel de referência" in p["parecer"]


def test_a_escolha_de_papel_do_auditor_vale(tmp_path, monkeypatch):
    """O auditor marca o contrato como referência: as exigências dele são conferidas no relatório."""
    montar_indice(tmp_path, monkeypatch, [CONTRATO, RELATORIO])
    a = analises.preparar_analise("O relatório de auditoria 2024 cumpre as exigências?", [CONTRATO, RELATORIO],
                                  {CONTRATO: "referencia"})
    assert a.dados["referencias"] == [CONTRATO] and a.dados["examinados"] == [RELATORIO]
    assert any("obriga-se a manter" in it["texto"] for it in a.dados["itens"])
    assert any(p["arquivo"] == CONTRATO and p["origem"] == "auditor" for p in a.dados["papeis"])


def test_acima_do_limite_as_que_sobram_sao_ditas(tmp_path, monkeypatch):
    """O edital tem 8 exigências (o limite); com o limite em 5, três ficam de fora e são ditas."""
    montar_indice(tmp_path, monkeypatch, [EDITAL, CONTRATO])
    pergunta = "Quais exigências do edital não estão evidenciadas no contrato 045/2024?"
    assert len(analises.preparar_analise(pergunta, [EDITAL, CONTRATO]).dados["itens"]) == 8
    monkeypatch.setattr(analises, "MAX_EXIGENCIAS", 5)
    a = analises.preparar_analise(pergunta, [EDITAL, CONTRATO])
    assert len(a.dados["itens"]) == 5 and [x["id"] for x in a.dados["nao_verificadas"]] == ["E6", "E7", "E8"]
    assert a.formato["properties"]["avaliacoes"]["items"]["properties"]["id"]["enum"] == ["E1", "E2", "E3", "E4", "E5"]
    ajustes = []
    d = analises.aplicar_analise(a.dados, [], ajustes, {}, [])
    assert any("fora desta consulta (limite de 5" in x for x in ajustes)
    assert "**Não verificadas nesta consulta (limite de 5):**" in "\n".join(analises.secao_da_analise(d))


# ---------------------------------------------------------------- esquema, stream, dossiê e reexecução


def test_esquema_pede_uma_avaliacao_por_id_antes_do_parecer(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    a = analises.preparar_analise(PERGUNTA, TODOS)
    props = list(a.formato["properties"])
    assert props[0] == "avaliacoes" and props[-3:] == ["parecer", "estado", "lacuna"]
    assert a.formato["properties"]["avaliacoes"]["items"]["properties"]["id"]["enum"] == [f"E{n}" for n in range(1, 9)]
    # o examinado inteiro está no contexto, antes das exigências
    assert [d.metadata["nome_arquivo"] for d in a.documentos][0] == RELATORIO


def test_rascunho_mostra_as_avaliacoes_e_so_cresce():
    import json

    bruto = json.dumps(saida_modelo("Ok.", avaliacoes=[{"id": "E1", "situacao": "EVIDENCIADA", "arquivo": "x", "pagina": 1,
                                                       "trecho_citado": "t", "justificativa": "porque sim"}]), ensure_ascii=False)
    r, anterior = Rascunho(), ""
    for i in range(0, len(bruto), 7):
        r.alimentar(bruto[i:i + 7])
        assert r.emitido.startswith(anterior)
        anterior = r.emitido
    assert r.emitido.startswith("## Exigências verificadas\n\n- E1 — evidenciada: porque sim") and "## Parecer" in r.emitido


def test_stream_dossie_e_reexecucao(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    llm = llm_falso(saida_modelo("Cinco de oito.", avaliacoes=_avaliacoes()))
    final = _consultar(llm, rota="/api/chat/stream")
    assert len(_do_sistema(final["parecer"])) == 3
    dossie = obter_dossie(final["query_id"])
    assert "avaliacoes" in dossie.parametros.formato_saida["properties"]
    assert "VERIFICAÇÃO DE EXIGÊNCIAS" in dossie.system_prompt and "E8 —" in dossie.system_prompt
    rel = reexecutar_consulta(final["query_id"], modo="mesmo_contexto", llm=llm)
    assert rel.status_determinismo == "determinismo_estrito" and "Exigência não evidenciada" in rel.resposta_reexecutada
    hoje = reexecutar_consulta(final["query_id"], modo="acervo_atual", llm=llm)
    assert hoje.prompt_identico and hoje.formato_identico and hoje.respostas_identicas


def test_ausencia_repetida_como_nao_conformidade_sem_trecho_sai_e_a_contagem_fica_sob_a_conclusao(tmp_path, monkeypatch):
    """Validação ao vivo, 21/11/2026: o 7B repetiu as 3 lacunas como NAO_CONFORMIDADE sem trecho e concluiu
    "atende a quatro das oito: E1, E2, E5 e E6" com E7 também evidenciada na própria avaliação."""
    montar_indice(tmp_path, monkeypatch, TODOS)
    saida = saida_modelo("O relatório atende a quatro das oito exigências: E1, E2, E5 e E6.", avaliacoes=_avaliacoes(), desvios=[
        ("NAO_CONFORMIDADE", "O relatório não menciona a independência do auditor em relação à entidade.", "", 0, ""),
        ("NAO_CONFORMIDADE", "O relatório não indica o número de registro no CRC.", "", 0, ""),
    ])
    p = _consultar(llm_falso(saida))["parecer"]
    assert [d["tipo"] for d in p["desvios_materiais"]] == ["EXIGENCIA_NAO_EVIDENCIADA"] * 3
    assert p["ajustes"][0] == ("Exigências conferidas pelo sistema, de 8: 5 evidenciadas (E1, E2, E5, E6, E7); "
                               "3 não evidenciadas (E3, E4, E8). Se a conclusão acima contar diferente, vale esta "
                               "contagem (ver \"Exigências verificadas\").")
