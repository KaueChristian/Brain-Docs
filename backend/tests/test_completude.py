"""
Base comum dos diferenciais #1, #4 e #5 (o documento inteiro em unidades, o
papel de cada documento) e o diferencial #1 — completude.

O que precisa valer:
- a página remontada dos pais sobrepostos é o texto da página, sem repetição
  nem perda; o artigo que passa de uma página para a outra é uma unidade só;
- o papel padrão sai do tipo e do título, e a escolha do auditor vence;
- "todas as cláusulas sobre X" lê TODO dispositivo de TODO documento da
  auditoria e devolve TODOS os que tratam de X (não o top-k), com os documentos
  sem ocorrência e o que não foi varrido;
- nenhuma ocorrência = abstenção do sistema, sem chamar o modelo;
- o que não coube na janela do modelo continua na lista, dito como tal;
- a falha da varredura não vira consulta comum em silêncio;
- a reexecução confere contra a varredura gravada.
"""
import re
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from ai_engine import analises
from data_processing.completude import pede_completude, tema_da_pergunta, varrer
from data_processing.papeis import EXAMINADO, REFERENCIA, papel_padrao, papeis_do_acervo, resolver_papeis
from data_processing.reproducibility import obter_dossie, reexecutar_consulta
from data_processing.unidades import frases, radical, textos_por_pagina, unidades_do_arquivo, unidades_do_texto
from main import app
from tests.apoio_analises import (
    ANTIGA, CONTRATO, CORPUS, EDITAL, MODELO, NOVA, PLANILHA, RELATORIO, eventos_sse, llm_falso,
    montar_indice, paginas_do_corpus, pais_do_corpus, saida_modelo,
)

TODOS = [EDITAL, CONTRATO, ANTIGA, NOVA, MODELO, RELATORIO]


def _norm(t):
    return re.sub(r"\s+", " ", t).strip()


# ---------------------------------------------------------------- unidades


def test_pagina_remontada_dos_pais_sobrepostos_e_o_texto_da_pagina():
    pais = pais_do_corpus(EDITAL)
    assert len(pais) > 1, "o edital precisa passar de um pai para o teste valer"
    remontadas = textos_por_pagina(pais)
    for pagina in paginas_do_corpus(EDITAL):
        assert _norm(remontadas[pagina.numero]) == _norm(pagina.texto)


def test_unidades_cortam_no_dispositivo_e_o_titulo_solto_vira_prefixo():
    us = unidades_do_texto(EDITAL, textos_por_pagina(pais_do_corpus(EDITAL)))
    rotulos = [u.rotulo for u in us]
    assert rotulos[1] == "Art. 1º (CAPÍTULO I - DO OBJETO)"
    assert us[1].texto.startswith("CAPÍTULO I - DO OBJETO Art. 1º O objeto")
    assert sum(r.startswith("Art.") for r in rotulos) == 25
    # o artigo que passa de uma página para a outra é uma unidade com as duas
    atravessa = [u for u in us if len(u.paginas) > 1]
    assert all(u.paginas == [u.pagina, u.pagina + 1] for u in atravessa)
    assert "".join(u.texto for u in us).count("§ 2º O prazo de execução") == 1


def test_unidade_que_atravessa_a_pagina_guarda_os_marcadores():
    paginas = {1: "CLÁUSULA TERCEIRA - DA VIGÊNCIA\nO prazo de vigência até 31/12/2025, contado da data",
               2: "de assinatura, admitida a prorrogação.\nCLÁUSULA QUARTA - DAS OBRIGAÇÕES\nA contratada obriga-se."}
    u1, u2 = unidades_do_texto(CONTRATO, paginas)
    assert u1.paginas == [1, 2] and u1.texto.endswith("admitida a prorrogação.")
    assert "Página: 1]" in u1.texto_marcado and "Página: 2]" in u1.texto_marcado
    assert u2.rotulo == "CLÁUSULA QUARTA - DAS OBRIGAÇÕES" and u2.paginas == [2]


def test_frases_nao_cortam_em_abreviatura_nem_no_numero_da_secao():
    assert frases("Art. 5º O descumprimento sujeita. Auditores Associados Ltda. Auditor: João.") == [
        "Art. 5º O descumprimento sujeita.", "Auditores Associados Ltda. Auditor: João."]
    assert frases("1. OPINIÃO O relatório deve opinar. O auditor deve assinar.") == [
        "1. OPINIÃO O relatório deve opinar.", "O auditor deve assinar."]


def test_radical_junta_genero_numero_e_sufixo():
    assert radical("garantia") == radical("garantias") == radical("garantido")
    assert radical("sanção") == radical("sanções")
    assert radical("fiscalização") == radical("fiscalizar") == radical("fiscalizado")
    # "fiscalização" não é "obrigações fiscais"
    assert radical("fiscalização") != radical("fiscais")
    assert radical("independente") == radical("independência")


# ---------------------------------------------------------------- papéis


def test_papel_padrao_sai_do_tipo_e_do_titulo():
    assert papel_padrao(EDITAL, {"tipo_documento": "edital"}).papel == REFERENCIA
    assert papel_padrao(ANTIGA, {"tipo_documento": "resolucao"}).papel == REFERENCIA
    assert papel_padrao(CONTRATO, {"tipo_documento": "contrato"}).papel == EXAMINADO
    p = papel_padrao(MODELO, {"tipo_documento": "relatorio_auditoria"}, "MODELO DE RELATÓRIO DO AUDITOR")
    assert (p.papel, p.origem) == (REFERENCIA, "titulo")
    assert papel_padrao(RELATORIO, {"tipo_documento": "indeterminado"}).papel == EXAMINADO
    assert papel_padrao(PLANILHA).origem == "dados"


def test_a_escolha_do_auditor_vence_o_padrao():
    papeis = resolver_papeis([EDITAL, CONTRATO], {CONTRATO: REFERENCIA, EDITAL: "lixo"},
                             metas={EDITAL: {"tipo_documento": "edital"}, CONTRATO: {"tipo_documento": "contrato"}})
    origem = {i.arquivo: i.origem for i in papeis.itens}
    assert papeis.papel_de(CONTRATO) == REFERENCIA and origem[CONTRATO] == "auditor"
    # escolha inválida não conta: vale o padrão
    assert papeis.papel_de(EDITAL) == REFERENCIA and origem[EDITAL] == "tipo"


def test_papeis_do_acervo_leem_o_indice(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    papeis = papeis_do_acervo(TODOS + [PLANILHA])
    assert set(papeis.de(REFERENCIA)) == {EDITAL, ANTIGA, NOVA, MODELO}
    assert set(papeis.de(EXAMINADO)) == {CONTRATO, RELATORIO, PLANILHA}


# ---------------------------------------------------------------- o pedido e o tema


@pytest.mark.parametrize("pergunta", [
    "Liste todas as cláusulas que tratam de garantia.",
    "Quais são todos os dispositivos do edital sobre fiscalização?",
    "Em todos os documentos, onde aparece a Lei nº 14.133/2021?",
    "Faça uma varredura sobre sanções, sem exceção.",
])
def test_pede_completude(pergunta):
    assert pede_completude(pergunta)


@pytest.mark.parametrize("pergunta", [
    "Qual é o prazo de vigência do contrato 045/2024?",
    "Quais sanções o edital do pregão 12/2024 prevê para o descumprimento das obrigações?",
    "A Resolução CFC nº 1.203/2009 ainda está em vigor?",
])
def test_pergunta_comum_nao_pede_completude(pergunta):
    assert not pede_completude(pergunta)


def test_tema_e_expressoes_alternativas_de_radicais():
    t = tema_da_pergunta("Liste todas as cláusulas sobre sanções e penalidades do contrato")
    assert t.expressoes == [[radical("sanções")], [radical("penalidades")]] and t.tipos == ["contrato"]
    t = tema_da_pergunta("Quais todos os trechos sobre garantia de execução?")
    assert t.expressoes == [[radical("garantia"), radical("execução")]]
    assert t.descrever() == "\"garantia execução\""
    t = tema_da_pergunta("Em todos os documentos, onde aparece a Lei nº 14.133/2021?")
    assert t.normas == [["lei", "14133", "2021"]] and not t.expressoes and not t.tipos


# ---------------------------------------------------------------- a varredura


def test_varredura_acha_todas_as_ocorrencias_e_diz_onde_nao_ha(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    por_arquivo = {a: unidades_do_arquivo(a) for a in TODOS}
    v = varrer(por_arquivo, tema_da_pergunta("todas as cláusulas sobre garantia"))
    assert [(o.unidade.arquivo, o.unidade.rotulo) for o in v.ocorrencias] == [(CONTRATO, "CLÁUSULA QUINTA - DA GARANTIA")]
    assert set(v.sem_ocorrencia) == set(TODOS) - {CONTRATO}
    assert v.unidades_avaliadas == sum(len(u) for u in por_arquivo.values())


def test_palavras_da_mesma_expressao_precisam_estar_todas(tmp_path, monkeypatch):
    """"garantia de execução": "execução" sozinha está em 20 artigos de fiscalização do edital."""
    montar_indice(tmp_path, monkeypatch, TODOS)
    por_arquivo = {a: unidades_do_arquivo(a) for a in TODOS}
    v = varrer(por_arquivo, tema_da_pergunta("todos os trechos sobre garantia de execução"))
    assert [o.unidade.rotulo for o in v.ocorrencias] == ["CLÁUSULA QUINTA - DA GARANTIA"]
    alternativas = varrer(por_arquivo, tema_da_pergunta("todos os trechos sobre garantia ou execução"))
    assert len(alternativas.ocorrencias) > 20


def test_varredura_nao_para_no_top_k(tmp_path, monkeypatch):
    """O edital tem a cláusula de fiscalização em 20 artigos; a busca comum devolve no máximo 10 pais."""
    montar_indice(tmp_path, monkeypatch, TODOS)
    a = analises.preparar_analise("Quais são todos os dispositivos do edital sobre fiscalização?", TODOS)
    rotulos = [o["rotulo"] for o in a.dados["ocorrencias"]]
    assert rotulos == [f"Art. {n}º" for n in range(6, 26)]
    # o termo como o documento o escreve, com acento (a nota do leitor mostrava "fiscalizacao")
    assert a.dados["ocorrencias"][0]["termos"] == ["fiscalização"]
    assert a.dados["restricao"].startswith("só os documentos do tipo citado") and len(a.documentos) == 20


def test_norma_citada_casa_pela_identidade(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    a = analises.preparar_analise("Em todos os documentos, onde aparece a Lei nº 14.133/2021?", TODOS)
    achadas = [(o["arquivo"], o["termos"][0]) for o in a.dados["ocorrencias"]]
    # "Lei nº 14.133, de 1º de abril de 2021" é a mesma lei
    assert len(achadas) == 5 and (EDITAL, "Lei nº 14.133") in achadas
    assert {x for x, _ in achadas} == {EDITAL, CONTRATO}
    # palavra solta ao lado da norma não vira tema: "habilitação" acharia a cláusula
    # quarta do contrato, que não cita a lei
    a = analises.preparar_analise("Em todos os documentos, onde aparece a Lei nº 14.133/2021 na habilitação?", TODOS)
    assert len(a.dados["ocorrencias"]) == 5


def test_ocorrencia_e_localizada_para_o_leitor(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    a = analises.preparar_analise("Liste todas as cláusulas que tratam de garantia.", TODOS)
    (o,) = a.dados["ocorrencias"]
    assert (o["arquivo"], o["pagina"]) == (CONTRATO, 2)
    assert o["verificacao"]["situacao"] == "conferido" and o["termos"] == ["garantia"]


# ---------------------------------------------------------------- a rota


def test_rota_responde_com_a_varredura_sem_rotear_nem_reescrever(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    llm = llm_falso(saida_modelo(
        "Há uma cláusula sobre garantia: a cláusula quinta do contrato.",
        base=[(CONTRATO, 2, "Será exigida garantia de execução correspondente a 5% (cinco por cento) do valor global do contrato", "garantia")]))
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.get_condensed_question") as condensar, \
         patch("api.routes.recuperar_documentos") as buscar:
        r = TestClient(app).post("/api/chat", json={"question": "Liste todas as cláusulas que tratam de garantia.",
                                                    "documentos": TODOS + [PLANILHA]}).json()
    assert not llm.with_structured_output.called and not condensar.called and not buscar.called
    p = r["parecer"]
    assert p["analise"]["tipo"] == "completude" and len(p["analise"]["ocorrencias"]) == 1
    assert "_doc" not in p["analise"]["ocorrencias"][0]
    assert [s["filename"] for s in r["sources"]] == [CONTRATO]
    secao = r["answer"].split("## Varredura completa", 1)[1]
    assert "1 ocorrência em 1 documento" in secao and "**Sem ocorrência:**" in secao and PLANILHA in secao
    assert [ln for ln in secao.splitlines() if ln.startswith("- ")][0].startswith(f"- {CONTRATO} — Página 2")
    dossie = obter_dossie(r["query_id"])
    assert dossie.etapas[0].etapa == "analisando" and dossie.reasoning_roteamento.startswith("Análise determinística")
    # o prompt diz ao modelo que a lista é completa
    assert "VARREDURA COMPLETA" in dossie.system_prompt and "Não afirme que existem outros" in dossie.system_prompt


def test_contrato_com_o_leitor_uma_linha_por_ocorrencia_na_ordem(tmp_path, monkeypatch):
    """`marcacoesPorLinha` (frontend) casa a n-ésima linha `- ` de "Varredura completa" com a n-ésima ocorrência."""
    from ai_engine.parecer import ParecerVerificado, renderizar_markdown

    montar_indice(tmp_path, monkeypatch, TODOS)
    a = analises.preparar_analise("Em todos os documentos, onde aparece a Lei nº 14.133/2021?", TODOS)
    d = analises.aplicar_analise(a.dados, [], [], {}, [])
    md = renderizar_markdown(ParecerVerificado(estado="ABSTENCAO", parecer="x", analise=d))
    secao, linhas = None, []
    for linha in md.split("\n"):
        titulo = re.match(r"^#{1,6}\s+(.+?)\s*$", linha)
        if titulo:
            secao = titulo.group(1).lower()
        elif secao == "varredura completa" and linha.startswith("- "):
            linhas.append(linha)
    assert len(linhas) == len(d["ocorrencias"]) == 5
    assert all(o["arquivo"] in linha for o, linha in zip(d["ocorrencias"], linhas))
    # e as seções de citação de sempre continuam fora dela
    assert md.index("## Relação de Evidências") < md.index("## Varredura completa")


def test_sem_ocorrencia_o_sistema_se_abstem_sem_chamar_o_modelo(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    llm = llm_falso(saida_modelo())
    with patch("api.routes.get_llm", return_value=llm):
        r = TestClient(app).post("/api/chat", json={"question": "Liste todas as cláusulas sobre caução.", "documentos": TODOS}).json()
    assert not llm.invoke.called and not llm.stream.called
    p = r["parecer"]
    assert p["estado"] == "ABSTENCAO" and p["origem"] == "sistema"
    assert "não encontrou nenhuma ocorrência de \"caução\"" in p["parecer"]
    assert p["analise"]["unidades_avaliadas"] > 70 and set(p["analise"]["sem_ocorrencia"]) == set(TODOS)


def test_o_que_nao_coube_na_janela_continua_na_lista(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    llm = llm_falso(saida_modelo("Vinte artigos tratam da fiscalização."))
    with patch("api.routes.get_llm", return_value=llm), patch("api.routes.orcamento_do_contexto", return_value=400):
        r = TestClient(app).post("/api/chat", json={"question": "Quais são todos os dispositivos do edital sobre fiscalização?",
                                                    "documentos": TODOS}).json()
    ocorrencias = r["parecer"]["analise"]["ocorrencias"]
    no_contexto = [o["no_contexto"] for o in ocorrencias]
    assert len(ocorrencias) == 20 and no_contexto[0] and not no_contexto[-1]
    assert len(r["sources"]) == sum(no_contexto)
    assert any("não couberam na janela" in a for a in r["parecer"]["ajustes"])
    assert "não coube na janela do modelo" in r["answer"]


def test_stream_anuncia_a_analise_e_entrega_a_varredura(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    llm = llm_falso(saida_modelo("Uma cláusula."))
    with patch("api.routes.get_llm", return_value=llm):
        texto = TestClient(app).post("/api/chat/stream", json={"question": "Liste todas as cláusulas sobre garantia.",
                                                               "documentos": TODOS}).text
    ev = eventos_sse(texto)
    assert {"type": "status", "stage": "analisando", "analise": "completude"} in ev
    assert ev[-1]["type"] == "done" and ev[-1]["parecer"]["analise"]["tipo"] == "completude"


def test_falha_da_varredura_vira_aviso_e_nao_silencio(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, TODOS)
    monkeypatch.setattr(analises, "preparar_analise", lambda *a, **k: (_ for _ in ()).throw(OSError("disco")))
    from tests.apoio import recuperacao
    from data_processing.unidades import documento_da_unidade

    doc = documento_da_unidade(unidades_do_arquivo(CONTRATO)[5])
    with patch("api.routes.get_llm", return_value=llm_falso(saida_modelo())), \
         patch("api.routes.get_condensed_question", return_value="garantia"), \
         patch("api.routes.recuperar_documentos", return_value=recuperacao(doc)):
        r = TestClient(app).post("/api/chat", json={"question": "Liste todas as cláusulas sobre garantia.", "documentos": TODOS}).json()
    assert "NÃO é exaustiva" in r["parecer"]["ajustes"][0] and "disco" in r["parecer"]["ajustes"][0]
    assert r["parecer"]["analise"] is None and "NÃO é exaustiva" in r["answer"]


def test_reexecucao_confere_contra_a_varredura_gravada(tmp_path, monkeypatch):
    store = montar_indice(tmp_path, monkeypatch, TODOS)
    llm = llm_falso(saida_modelo("Uma cláusula."))
    with patch("api.routes.get_llm", return_value=llm):
        qid = TestClient(app).post("/api/chat", json={"question": "Liste todas as cláusulas sobre garantia.",
                                                      "documentos": TODOS}).json()["query_id"]
    rel = reexecutar_consulta(qid, modo="mesmo_contexto", llm=llm)
    assert rel.status_determinismo == "determinismo_estrito"
    # o contrato sai do acervo: no mesmo contexto nada muda; no acervo de hoje, a varredura não acha mais nada
    for chave in [k for k in store.yield_keys() if k.startswith("CONTRATO")]:
        store.mdelete([chave])
    from data_processing import unidades
    monkeypatch.setitem(unidades._cache, "carimbo", None)
    assert reexecutar_consulta(qid, modo="mesmo_contexto", llm=llm).respostas_identicas
    hoje = reexecutar_consulta(qid, modo="acervo_atual", llm=llm)
    assert not hoje.respostas_identicas and "não encontrou nenhuma ocorrência" in hoje.resposta_reexecutada
