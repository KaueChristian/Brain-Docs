"""
Parecer estruturado (PRM-3) e estados de evidência verificáveis (PRM-2).

O que precisa valer, e que antes da Etapa 3 era só instrução em prosa:
- a página citada é a página onde o trecho ESTÁ (pelo marcador no texto), não
  a que o modelo declarou — erro medido no gabarito (sanções e revogação, 3/3);
- trecho que não está em nenhum documento do contexto é marcado, nunca aceito;
- "evidência direta" sem nenhum trecho localizável é rebaixada;
- norma citada na pergunta e ausente do contexto vira desvio, mesmo que o
  modelo esqueça (BUG-PRM-2);
- o rascunho do streaming só cresce por acréscimo (a tela não desfaz texto).
"""
import json

import pytest

from ai_engine.parecer import (
    SCHEMA_PARECER,
    ItemBaseModelo,
    DesvioModelo,
    ParecerModelo,
    Rascunho,
    TrechoContexto,
    finalizar_sintese,
    localizar_citacao,
    parecer_sem_documentos,
    renderizar_markdown,
    renderizar_rascunho,
    verificar_parecer,
)
from core.config import settings
from data_processing import coord_store


def _contrato():
    return TrechoContexto(
        arquivo="CONTRATO_045_2024.pdf", pagina_inicial=1, pagina_final=2,
        conteudo=(
            "--- [Documento: CONTRATO_045_2024.pdf | Página: 1] ---\n"
            "CLÁUSULA PRIMEIRA – DO OBJETO. Prestação de serviços de auditoria independente "
            "sobre as demonstrações contábeis do Município.\n"
            "--- [Documento: CONTRATO_045_2024.pdf | Página: 2] ---\n"
            "CLÁUSULA TERCEIRA – DA VIGÊNCIA. O presente contrato terá vigência até 31/12/2025, "
            "contada da data de sua assinatura."
        ),
    )


def _edital():
    return TrechoContexto(
        arquivo="EDITAL_PREGAO_12_2024.pdf", pagina_inicial=1, pagina_final=1,
        conteudo="--- [Documento: EDITAL_PREGAO_12_2024.pdf | Página: 1] ---\n"
                 "Art. 9º O prazo de execução dos serviços será de 180 (cento e oitenta) dias.",
    )


def test_trecho_na_pagina_declarada_e_conferido():
    loc, arquivo, pagina = localizar_citacao(
        "O presente contrato terá vigência até 31/12/2025", "CONTRATO_045_2024.pdf", 2, [_contrato()])
    assert loc.situacao == "conferido"
    assert (arquivo, pagina) == ("CONTRATO_045_2024.pdf", 2)
    assert loc.cobertura == 1.0


def test_pagina_errada_e_corrigida_pelo_marcador_do_texto():
    # O caso do gabarito: o modelo cita a primeira página do bloco, o fato está em outra.
    loc, arquivo, pagina = localizar_citacao(
        "O presente contrato terá vigência até 31/12/2025", "CONTRATO_045_2024.pdf", 1, [_contrato()])
    assert loc.situacao == "local_corrigido"
    assert pagina == 2 and loc.pagina_declarada == 1


def test_texto_repetido_em_duas_paginas_nao_e_corrigido_para_a_outra():
    # o edital do corpus repete artigos entre páginas: as duas ocorrências casam
    # igual, e a declarada pelo modelo não é erro
    p1 = TrechoContexto(arquivo="E.pdf", pagina_inicial=1, pagina_final=1,
                        conteudo="--- [Documento: E.pdf | Página: 1] ---\nArt. 14º A fiscalização será exercida pela Administração.")
    p4 = TrechoContexto(arquivo="E.pdf", pagina_inicial=4, pagina_final=4,
                        conteudo="--- [Documento: E.pdf | Página: 4] ---\nArt. 14º A fiscalização será exercida pela Administração.")
    loc, _, pagina = localizar_citacao("A fiscalização será exercida pela Administração", "E.pdf", 4, [p1, p4])
    assert loc.situacao == "conferido" and pagina == 4
    loc, _, pagina = localizar_citacao("A fiscalização será exercida pela Administração", "E.pdf", 1, [p1, p4])
    assert loc.situacao == "conferido" and pagina == 1


def test_arquivo_trocado_e_corrigido():
    loc, arquivo, pagina = localizar_citacao(
        "O prazo de execução dos serviços será de 180", "CONTRATO_045_2024.pdf", 1, [_contrato(), _edital()])
    assert loc.situacao == "local_corrigido"
    assert (arquivo, pagina) == ("EDITAL_PREGAO_12_2024.pdf", 1)


def test_citacao_ignora_acento_caixa_e_pontuacao_e_tolera_palavra_pulada():
    loc, _, pagina = localizar_citacao(
        "o presente CONTRATO tera vigencia ate 31 12 2025 contada da data assinatura",
        "CONTRATO_045_2024.pdf", 2, [_contrato()])
    assert loc.situacao == "conferido" and pagina == 2
    # o trecho mostrado é o do DOCUMENTO, com a grafia dele
    assert "terá vigência até 31/12/2025" in loc.trecho_localizado


def test_trecho_inexistente_nao_e_aceito():
    loc, arquivo, pagina = localizar_citacao(
        "A multa por atraso será de 2% ao dia sobre o valor do contrato", "CONTRATO_045_2024.pdf", 2, [_contrato()])
    assert loc.situacao == "nao_localizado"
    assert loc.trecho_localizado is None and loc.coordenadas == []
    # sem achado, não há o que pôr no lugar: fica o declarado
    assert (arquivo, pagina) == ("CONTRATO_045_2024.pdf", 2)


def test_citacao_de_documento_fora_do_contexto_nao_e_aceita():
    # o trecho existe no acervo, mas não no que o modelo leu NESTA consulta
    loc, _, _ = localizar_citacao(
        "O prazo de execução dos serviços será de 180", "EDITAL_PREGAO_12_2024.pdf", 1, [_contrato()])
    assert loc.situacao == "nao_localizado"


def test_evidencia_direta_sem_trecho_localizado_e_rebaixada():
    modelo = ParecerModelo(parecer="Há multa de 2%.", estado="EVIDENCIA_DIRETA", base_normativa=[
        ItemBaseModelo(arquivo="CONTRATO_045_2024.pdf", pagina=2,
                       trecho_citado="multa de dois por cento ao dia sobre o valor", fundamento="")])
    p = verificar_parecer(modelo, [_contrato()])
    assert p.estado == "APROXIMACAO_FUNDAMENTADA"
    assert p.estado_declarado == "EVIDENCIA_DIRETA"
    assert p.lacuna  # quem rebaixou nomeia a lacuna
    assert any("rebaixado" in a for a in p.ajustes)
    assert "o modelo declarou EVIDÊNCIA DIRETA" in renderizar_markdown(p)


def test_evidencia_direta_com_trecho_localizado_e_mantida():
    modelo = ParecerModelo(parecer="Vigência até 31/12/2025.", estado="EVIDENCIA_DIRETA", base_normativa=[
        ItemBaseModelo(arquivo="CONTRATO_045_2024.pdf", pagina=2,
                       trecho_citado="O presente contrato terá vigência até 31/12/2025", fundamento="prazo")])
    p = verificar_parecer(modelo, [_contrato()])
    assert p.estado == "EVIDENCIA_DIRETA" and p.ajustes == []
    assert [r.model_dump() for r in p.relacao_evidencias] == [
        {"arquivo": "CONTRATO_045_2024.pdf", "pagina": 2, "conferido": True}]


def test_citacao_inexistente_e_registrada_mesmo_se_o_modelo_esquecer():
    modelo = ParecerModelo(parecer="Não consta.", estado="ABSTENCAO", lacuna="norma ausente")
    p = verificar_parecer(modelo, [_contrato()], ["Resolução CFC nº 9.999/2099"])
    desvio = p.desvios_materiais[0]
    assert desvio.tipo == "CITACAO_INEXISTENTE" and desvio.origem == "sistema"
    assert "9.999/2099" in desvio.descricao


def test_citacao_inexistente_de_norma_que_a_pergunta_nao_cita_e_descartada():
    # medido no gabarito: "a pergunta menciona a Resolução CFC nº 9.999/2099"
    # numa pergunta sobre o valor do contrato
    modelo = ParecerModelo(parecer="R$ 248.500,00.", estado="EVIDENCIA_DIRETA", desvios_materiais=[
        DesvioModelo(tipo="CITACAO_INEXISTENTE",
                     descricao="A pergunta menciona a Resolução CFC nº 9.999/2099, que não consta na base."),
        DesvioModelo(tipo="CITACAO_INEXISTENTE", descricao="A pergunta pressupõe uma norma que não consta.")])
    p = verificar_parecer(modelo, [_contrato()], [], pergunta="Qual é o valor global do contrato 045/2024?")
    assert p.desvios_materiais == []
    assert sum("descartado" in a for a in p.ajustes) == 2
    # a mesma citação, quando a pergunta a faz, fica — mesmo que o número da norma
    # apareça no contexto (refs vazio): mencionar o número não é conter a norma.
    # A primeira versão do guarda-corpo descartava este achado certo (gabarito, 3/3).
    p = verificar_parecer(modelo, [_contrato()], [], pergunta="O que a Resolução CFC nº 9.999/2099 diz?")
    assert [d.descricao[:30] for d in p.desvios_materiais] == ["A pergunta menciona a Resoluçã", "A pergunta pressupõe uma norma"]
    assert not any("descartado" in a for a in p.ajustes)


def test_citacao_inexistente_de_outra_norma_que_nao_a_da_pergunta_e_descartada():
    modelo = ParecerModelo(parecer="x", estado="ABSTENCAO", lacuna="y", desvios_materiais=[
        DesvioModelo(tipo="CITACAO_INEXISTENTE", descricao="O art. 96 da Lei nº 14.133/2021 não consta.")])
    p = verificar_parecer(modelo, [_contrato()], [], pergunta="O que a Resolução CFC nº 9.999/2099 diz?")
    assert p.desvios_materiais == []


def test_citacao_inexistente_que_o_modelo_ja_apontou_nao_e_duplicada():
    modelo = ParecerModelo(parecer="Não consta.", estado="ABSTENCAO", lacuna="x", desvios_materiais=[
        DesvioModelo(tipo="CITACAO_INEXISTENTE", descricao="A Resolução CFC 9.999/2099 não consta na base.")])
    p = verificar_parecer(modelo, [_contrato()], ["Resolução CFC nº 9.999/2099"])
    assert len(p.desvios_materiais) == 1 and p.desvios_materiais[0].origem == "modelo"


def test_markdown_tem_sempre_as_4_secoes_e_os_estados_que_a_tela_realca():
    md = renderizar_markdown(parecer_sem_documentos(["Lei 1.234/2020"]))
    for secao in ("## Parecer", "## Base Normativa", "## Desvios Materiais", "## Relação de Evidências"):
        assert secao in md
    assert "ABSTENÇÃO" in md and "Citação inexistente" in md


def test_desvio_sem_trecho_nao_exibe_pagina_que_nao_foi_conferida():
    modelo = ParecerModelo(parecer="x", estado="ABSTENCAO", lacuna="y", desvios_materiais=[
        DesvioModelo(tipo="LACUNA", descricao="O edital não especifica as sanções.",
                     arquivo="EDITAL_PREGAO_12_2024.pdf", pagina=4)])
    md = renderizar_markdown(verificar_parecer(modelo, [_edital()]))
    assert "O edital não especifica as sanções. — EDITAL_PREGAO_12_2024.pdf" in md
    assert "Página 4" not in md


def test_abstencao_do_sistema_nao_tem_estado_declarado_pelo_modelo():
    p = parecer_sem_documentos([])
    assert p.estado == "ABSTENCAO" and p.estado_declarado is None and p.origem == "sistema"


def _json_exemplo():
    """Na ordem de `SCHEMA_PARECER`, que é a ordem em que o Ollama faz o modelo gerar."""
    return json.dumps({
        "base_normativa": [{"arquivo": "CONTRATO_045_2024.pdf", "pagina": 2,
                            "trecho_citado": "O presente contrato terá vigência até 31/12/2025",
                            "fundamento": "Fixa o termo final."}],
        "desvios_materiais": [{"tipo": "LACUNA", "descricao": "Não há cláusula de prorrogação.",
                               "arquivo": "", "pagina": 0, "trecho_citado": ""}],
        "parecer": "A vigência do contrato vai até 31/12/2025, conforme a cláusula terceira.",
        "estado": "EVIDENCIA_DIRETA",
        "lacuna": "",
    }, ensure_ascii=False)


@pytest.mark.parametrize("passo", [1, 2, 3, 7, 17])
def test_rascunho_so_cresce_por_acrescimo(passo):
    bruto = _json_exemplo()
    completo = renderizar_rascunho(json.loads(bruto))
    r = Rascunho()
    emitido = ""
    for i in range(0, len(bruto), passo):
        emitido += r.alimentar(bruto[i:i + passo])
        # o que já foi para a tela é sempre prefixo do rascunho do JSON inteiro
        assert completo.startswith(emitido)
    assert emitido == completo
    # o rascunho segue a ordem de geração: evidências, desvios, conclusão
    assert emitido.index("## Base Normativa") < emitido.index("## Desvios Materiais") < emitido.index("## Parecer")
    assert "31/12/2025" in emitido


def test_finalizar_confere_e_renderiza():
    res = finalizar_sintese(_json_exemplo(), False, [_contrato()], [])
    assert res.parecer.base_normativa[0].verificacao.situacao == "conferido"
    assert "trecho conferido no documento" in res.markdown
    assert "CONTRATO_045_2024.pdf — Página 2" in res.markdown


def test_finalizar_json_cortado_recupera_o_que_chegou_e_avisa():
    completo = _json_exemplo()
    bruto = completo[:completo.index('"parecer"') + 30]  # cortado no meio da conclusão
    res = finalizar_sintese(bruto, True, [_contrato()], [], aviso_corte="\n\nAVISO-DE-CORTE")
    assert res.parecer is not None
    assert res.parecer.parecer.startswith("A vigência")
    # os trechos que chegaram a ser gerados foram conferidos mesmo assim
    assert res.parecer.base_normativa[0].verificacao.situacao == "conferido"
    # sem o campo "estado", o sistema não presume evidência direta
    assert res.parecer.estado == "ABSTENCAO"
    assert any("incompleta" in a for a in res.parecer.ajustes)
    assert res.markdown.endswith("AVISO-DE-CORTE")


def test_saida_que_nao_e_json_e_mostrada_como_nao_conferida():
    res = finalizar_sintese("## Parecer\ntexto livre", False, [_contrato()], [])
    assert res.parecer is None
    assert "texto livre" in res.markdown and "Nada neste texto foi conferido" in res.markdown


def test_esquema_restringe_estados_e_tipos():
    props = SCHEMA_PARECER["properties"]
    assert props["estado"]["enum"] == ["EVIDENCIA_DIRETA", "APROXIMACAO_FUNDAMENTADA", "ABSTENCAO"]
    assert props["desvios_materiais"]["items"]["properties"]["tipo"]["enum"] == [
        "NAO_CONFORMIDADE", "LACUNA", "CITACAO_INEXISTENTE"]
    # trechos -> desvios -> conclusão (a sequência do PRM-1); as outras duas ordens
    # medidas erraram 3/3 uma pergunta do gabarito cada (ver SCHEMA_PARECER)
    assert list(props) == ["base_normativa", "desvios_materiais", "parecer", "estado", "lacuna"]


def test_trecho_conferido_ganha_as_coordenadas_da_pagina(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "COORD_STORE_DIR", str(tmp_path))
    palavras = "O presente contrato terá vigência até 31/12/2025, contada".split()

    class Pag:
        numero, origem, largura, altura = 2, "nativo", 600, 800
        palavras = []

    pag = Pag()
    from data_processing.ocr_pipeline import PalavraPosicionada
    pag.palavras = [PalavraPosicionada(t, 0.1 + 0.08 * i, 0.30, 0.17 + 0.08 * i, 0.32) for i, t in enumerate(palavras)]
    coord_store.salvar_coordenadas("CONTRATO_045_2024.pdf", [pag])

    loc, _, _ = localizar_citacao("presente contrato terá vigência até 31/12/2025",
                                  "CONTRATO_045_2024.pdf", 2, [_contrato()])
    assert loc.situacao == "conferido"
    assert len(loc.coordenadas) == 1  # uma linha
    caixa = loc.coordenadas[0]
    assert caixa.pagina == 2
    # da 2ª palavra ("presente") à 7ª ("31/12/2025,")
    assert caixa.x0 == pytest.approx(0.18) and caixa.x1 == pytest.approx(0.65)


def test_caixas_do_trecho_aceita_corte_no_meio_de_uma_palavra_do_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "COORD_STORE_DIR", str(tmp_path))

    class Pag:
        numero, origem, largura, altura = 1, "nativo", 600, 800
        palavras = []

    from data_processing.ocr_pipeline import PalavraPosicionada
    pag = Pag()
    pag.palavras = [PalavraPosicionada("Contrato", 0.1, 0.1, 0.2, 0.12),
                    PalavraPosicionada("nº", 0.21, 0.1, 0.24, 0.12),
                    PalavraPosicionada("045/2024", 0.25, 0.1, 0.35, 0.12)]
    coord_store.salvar_coordenadas("x.pdf", [pag])
    assert [c["t"] for c in coord_store.caixas_do_trecho("x.pdf", 1, "2024")] == ["045/2024"]
    assert coord_store.caixas_do_trecho("x.pdf", 1, "inexistente") == []
