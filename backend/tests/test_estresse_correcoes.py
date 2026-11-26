"""
Testes de regressao para os 6 achados revelados pelo benchmark pesado de estresse
(PDF 58 pags x CSV 25.000 linhas, 24/11/2026) + suporte a CSV brasileiro (';') e BUG-TAB-2.
"""

from __future__ import annotations

import io
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from langchain_core.documents import Document

from ai_engine import analises
from ai_engine.parecer import ParecerModelo, TrechoContexto, verificar_parecer
from api.routes import (
    _parece_consulta_documental_nao_tabular,
    _parece_consulta_hibrida,
    parecer_de_abstencao,
    rotear_pergunta,
)
from ai_engine.prompts import AUDITOR_PERSONA_INSTRUCTIONS, detectar_referencias_nao_evidenciadas, referencias_na_pergunta
from data_processing.metadata_extractor import extrair_normas_citadas
from data_processing.pandas_calc import (
    _agente_nao_convergiu,
    _descobrir_variacoes_na_planilha,
    _formatar_float_br,
    _ler_csv_inteligente,
    get_pandas_audit_agent,
    run_tabular_query,
)
from data_processing.reconciliacao import (
    MAX_LINHAS_NO_RESUMO,
    MAX_NUMEROS_EXCLUIDAS,
    Regra,
    pede_reconciliacao,
    reconciliar_planilha,
)
from data_processing.vigencia import DataReferencia, chave_norma, normas_no_texto
from data_processing.vigencia_acervo import avaliar_documentos
from datetime import date


# ---------------------------------------------------------------------------
# 1. Vigencia multi-pai (achado E08A)
# ---------------------------------------------------------------------------


class _DocStoreMemoria:
    def __init__(self, docs):
        self._itens = [(f"id-{i}", d) for i, d in enumerate(docs)]
        self.versao = 1

    def todos_itens(self):
        return list(self._itens)


def test_vigencia_multipai_localiza_clausula_em_outro_pai(monkeypatch):
    """
    Em documentos longos, a pergunta recupera o pai da pag. 6 (reajuste),
    enquanto a clausula de vigencia esta no pai da pag. 4. O desvio
    NORMA_FORA_DE_VIGENCIA precisa localizar o trecho na pag. 4 (conferido),
    nao sair como sem_trecho.
    """
    arq = "CONTRATO_142_2024.pdf"
    meta_comum = {
        "nome_arquivo": arq,
        "tipo_documento": "contrato",
        "vigencia_inicio": "2024-03-01",
        "vigencia_fim": "2026-02-28",
        "status_vigencia": "vigente",
    }
    pai_p4 = Document(
        page_content=(
            f"--- [Documento: {arq} | Página: 4] ---\n"
            "CLÁUSULA TERCEIRA - DA VIGÊNCIA\n"
            "Este contrato entra em vigor a partir de 01/03/2024 e terá prazo de vigência até 28/02/2026."
        ),
        metadata={**meta_comum, "pagina": 4, "pagina_inicial": 4, "pagina_final": 4},
    )
    pai_p6 = Document(
        page_content=(
            f"--- [Documento: {arq} | Página: 6] ---\n"
            "CLÁUSULA OITAVA - DO REAJUSTE\n"
            "Os valores serão reajustados pelo índice oficial IPCA-IBGE."
        ),
        metadata={**meta_comum, "pagina": 6, "pagina_inicial": 6, "pagina_final": 6},
    )

    store = _DocStoreMemoria([pai_p4, pai_p6])
    monkeypatch.setattr("data_processing.vigencia_acervo._docstore", lambda: store)
    monkeypatch.setattr("data_processing.vigencia_acervo._cache", {"carimbo": None, "registro": {}})

    ref = DataReferencia(date(2026, 6, 15), "pergunta")
    # Só o pai da página 6 entrou no contexto da consulta
    ctx_vig = avaliar_documentos([pai_p6], ref, escopo={arq})
    assert len(ctx_vig.itens) == 1
    assert ctx_vig.itens[0].situacao == "encerrado"
    assert "28/02/2026" in ctx_vig.itens[0].trecho

    modelo = ParecerModelo(
        base_normativa=[{
            "arquivo": arq,
            "pagina": 6,
            "trecho_citado": "Os valores serão reajustados pelo índice oficial IPCA-IBGE.",
            "fundamento": "Índice de reajuste.",
        }],
        desvios_materiais=[],
        parecer="O índice oficial de reajuste é o IPCA-IBGE.",
        estado="EVIDENCIA_DIRETA",
        lacuna="",
    )
    ctx_trechos = [TrechoContexto(arquivo=arq, conteudo=pai_p6.page_content, pagina_inicial=6, pagina_final=6)]
    verificado = verificar_parecer(
        modelo,
        ctx_trechos,
        pergunta="Em 15/06/2026, qual o índice de reajuste?",
        vigencia=ctx_vig,
    )
    d_vig = [d for d in verificado.desvios_materiais if d.tipo == "NORMA_FORA_DE_VIGENCIA"]
    assert len(d_vig) == 1
    assert d_vig[0].pagina == 4
    assert d_vig[0].verificacao.situacao == "conferido"
    assert "28/02/2026" in (d_vig[0].verificacao.trecho_localizado or "")


# ---------------------------------------------------------------------------
# 2. Reconciliacao: preambulo no contexto + guarda-corpo contra falsa abstencao (E02)
# ---------------------------------------------------------------------------


def test_reconciliacao_guarda_corpo_corrige_falsa_abstencao_do_modelo():
    """Se o codigo reconciliou 370 linhas e o 7B devolver ABSTENCAO, promove para EVIDENCIA_DIRETA."""
    modelo = ParecerModelo(
        base_normativa=[],
        desvios_materiais=[],
        parecer="Não consta o contrato no contexto.",
        estado="ABSTENCAO",
        lacuna="O contrato não consta no contexto.",
    )
    analise_dados = {
        "tipo": "reconciliacao",
        "documentos": ["CONTRATO_142_2024.pdf"],
        "identificadores": {"CONTRATO_142_2024.pdf": "142/2024"},
        "planilhas": [{
            "planilha": "RAZAO.csv",
            "documentos": ["CONTRATO_142_2024.pdf"],
            "colunas": {"valor": "valor_pago", "data": "data_pagamento", "id": "nota_fiscal", "contrato": "contrato"},
            "linhas_total": 25000,
            "linhas_verificadas": 370,
            "filtro": {"coluna": "contrato", "valor": "142/2024", "linhas_excluidas": 24630, "linhas_excluidas_numeros": []},
            "regras": [{"id": "R1", "tipo": "VALOR_MAXIMO", "parametro": 65000.0, "descricao": "acima de R$ 65.000,00", "origem": "pergunta"}],
            "divergencias": [{"regra": "R1", "linhas": [{"linha": 384, "id": "NF-1", "data": "2025-04-06", "valor": 91800.0}], "resumo": "1 pagamento acima"}],
            "nao_aplicadas": [],
        }],
    }
    ver = verificar_parecer(modelo, [], pergunta="Confira pagamentos acima de R$ 65.000,00", analise=analise_dados)
    assert ver.estado == "EVIDENCIA_DIRETA"
    assert ver.estado_declarado == "ABSTENCAO"
    assert ver.lacuna == ""
    assert any("reconciliou 370 linha(s)" in a for a in ver.ajustes)


def test_reconciliacao_inclui_preambulo_no_contexto(tmp_path, monkeypatch):
    from tests.apoio_analises import CONTRATO, PAGAMENTOS, PLANILHA, montar_indice

    montar_indice(tmp_path, monkeypatch, [CONTRATO], planilha=True)
    df = pd.read_csv(io.StringIO("\n".join(",".join(l) for l in PAGAMENTOS)))
    df.name = PLANILHA
    an = analises._preparar_reconciliacao("Confira todos os pagamentos contra o contrato 045/2024.", {CONTRATO, PLANILHA}, [df])
    # A primeira unidade (preambulo com o numero do contrato) deve estar nos documentos enviados ao modelo
    assert any("CONTRATO ADMINISTRATIVO Nº 045/2024" in d.page_content for d in an.documentos)
    assert "identificador 045/2024" in an.bloco
    assert "NÃO declare ABSTENCAO" in an.bloco


# ---------------------------------------------------------------------------
# 3. Detector de normas com orgaos compostos / barra (achado E09A)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("pergunta,esperado_digitos", [
    ("O que determina a Portaria SGD/MGI nº 9.999/2099 sobre o contrato?", "99992099"),
    ("Conforme a Instrução Normativa SGD/ME nº 94/2022, qual o prazo?", "942022"),
    ("O Acórdão TCU nº 1.850/2024 se aplica aqui?", "18502024"),
    ("Qual a regra da Resolução BCB nº 4.893/2021?", "48932021"),
    ("O que diz a resolução cfc 9.999/2099?", "99992099"),
])
def test_detector_normas_orgaos_com_barra_e_siglas(pergunta, esperado_digitos):
    refs = detectar_referencias_nao_evidenciadas(pergunta, "contexto sem a norma")
    assert refs, f"Não detectou referência em: {pergunta}"
    assert any(esperado_digitos in "".join(ch for ch in r if ch.isdigit()) for r in refs)
    assert referencias_na_pergunta(pergunta)


def test_detector_normas_nao_gera_falso_positivo_com_preposicao():
    assert detectar_referencias_nao_evidenciadas("O que mudou na Lei em 2020 e na Portaria de 2024?", "") == []


def test_abstencao_rec2_emite_citacao_inexistente_para_portaria_sgd_mgi():
    _, parecer = parecer_de_abstencao("O que determina a Portaria SGD/MGI nº 9.999/2099 sobre o contrato 142/2024?")
    assert parecer.estado == "ABSTENCAO"
    assert any(d.tipo == "CITACAO_INEXISTENTE" for d in parecer.desvios_materiais)


def test_vigencia_e_metadata_extractor_reconhecem_orgao_com_barra():
    texto = "Conforme a Instrução Normativa SGD/ME nº 94/2022 e a Portaria SGD/MGI nº 9.999/2099."
    assert chave_norma("Portaria SGD/MGI nº 9.999/2099") == ("portaria", "9999", "2099")
    assert len(normas_no_texto(texto)) == 2
    normas_meta = extrair_normas_citadas(texto)
    assert any("94/2022" in n for n in normas_meta)
    assert any("9.999/2099" in n for n in normas_meta)


# ---------------------------------------------------------------------------
# 4. Reconciliacao O(N) e teto de linhas_excluidas_numeros (achado 5)
# ---------------------------------------------------------------------------


def test_reconciliacao_escala_trunca_lista_excluidas_mantendo_contagem():
    n_outros = 500
    linhas = [
        {"data_pagamento": "10/05/2025", "nota_fiscal": f"NF-OUT-{i}", "contrato": "999/2024", "valor_pago": 100.0}
        for i in range(n_outros)
    ]
    linhas.append({"data_pagamento": "10/05/2025", "nota_fiscal": "NF-ALVO-1", "contrato": "142/2024", "valor_pago": 80000.0})
    df = pd.DataFrame(linhas)
    regra = Regra("", "VALOR_MAXIMO", 75000.0, "máximo R$ 75.000,00", "documento")
    res = reconciliar_planilha(df, "BIG.csv", [regra], {"C.pdf": "142/2024"})
    assert res.linhas_total == n_outros + 1
    assert res.linhas_verificadas == 1
    assert res.filtro["linhas_excluidas"] == n_outros
    assert len(res.filtro["linhas_excluidas_numeros"]) == MAX_NUMEROS_EXCLUIDAS
    assert res.filtro.get("linhas_excluidas_truncado") is True
    assert len(res.divergencias) == 1
    assert res.divergencias[0].linhas[0].numero == n_outros + 2


# ---------------------------------------------------------------------------
# 5. Pandas: CSV ';' (Excel BR) + tratamento BUG-TAB-2 (achado 4)
# ---------------------------------------------------------------------------


def test_ler_csv_inteligente_suporta_ponto_e_virgula_com_bom(tmp_path):
    arq = tmp_path / "excel_br.csv"
    arq.write_text("\ufeffdata_pagamento;nota_fiscal;contrato;valor_pago\n10/01/2025;NF-1;142/2024;41.416,67\n", encoding="utf-8")
    df = _ler_csv_inteligente(str(arq))
    assert list(df.columns) == ["data_pagamento", "nota_fiscal", "contrato", "valor_pago"]
    assert len(df) == 1
    assert df.iloc[0]["nota_fiscal"] == "NF-1"


def test_pandas_parsing_error_vira_abstencao_em_portugues():
    assert _agente_nao_convergiu("An output parsing error occurred. Pass handle_parsing_errors=True")
    fake_agent = MagicMock()
    fake_agent.invoke.side_effect = ValueError("Could not parse LLM output: resposta fora do formato")
    fake_df = pd.DataFrame({"valor": [10, 20]})
    fake_df.name = "t.csv"
    with patch("data_processing.pandas_calc.get_pandas_audit_agent", return_value=fake_agent), \
         patch("data_processing.pandas_calc.get_all_dataframes", return_value=[fake_df]), \
         patch("data_processing.pandas_calc.get_llm", return_value=MagicMock(invoke=MagicMock(return_value=MagicMock(content="soma")))):
        res = run_tabular_query("qual a soma?")
    assert "Não foi possível concluir o cálculo" in res["answer"]
    assert "Could not parse" not in res["answer"]


def test_formatar_float_br_elimina_notacao_cientifica():
    assert _formatar_float_br(210002.34) == "210.002,34"
    assert _formatar_float_br(875083675.42) == "875.083.675,42"
    assert _formatar_float_br(-1234.5) == "-1.234,50"
    # Confirma integracao com pd.option_context usada em run_tabular_query
    df = pd.DataFrame({"soma": [875083675.42, 210002.34]})
    with pd.option_context("display.float_format", _formatar_float_br):
        texto = str(df)
    assert "875.083.675,42" in texto
    assert "210.002,34" in texto
    assert "e+" not in texto.lower()


def test_get_pandas_audit_agent_suffix_nao_tem_variaveis_extras():
    """Garante que o suffix customizado nunca tenha chaves soltas '{...}' quebrando PromptTemplate."""
    from langchain_core.language_models.fake import FakeListLLM

    fake_df = pd.DataFrame({"valor_pago": [100.0, 200.0], "status": ["OK", "OK"]})
    fake_df.name = "teste.csv"
    with patch("data_processing.pandas_calc.get_all_dataframes", return_value=[fake_df]), \
         patch("data_processing.pandas_calc.get_llm", return_value=FakeListLLM(responses=["Final Answer: 300"])):
        agent = get_pandas_audit_agent()
    assert agent is not None
    # Executa uma chamada simples com FakeListLLM: se o PromptTemplate tivesse
    # qualquer chave solta '{...}', levantaria KeyError/ValueError na formatacao.
    out = agent.invoke({"input": "qual a soma?"})
    assert "300" in out["output"]


# ---------------------------------------------------------------------------
# 6. Roteador: perguntas documentais nao desviam para TABULAR com CSV presente
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("pergunta", [
    "Qual é o valor global do contrato 142/2024?",
    "Qual é o prazo de retenção imutável WORM no Lote 06 e quantos testes de intrusão (pentest) por ano são exigidos no Lote 12?",
    "Na ficha operacional da unidade regional UR-09, qual o código da sala técnica e a quantidade de estações atendidas?",
    "Qual a disponibilidade mensal mínima, RTO e RPO dos sistemas críticos Tier 0?",
])
def test_roteador_reclassifica_pergunta_documental_para_semantic_mesmo_com_csv(pergunta):
    df = pd.DataFrame({"ordem_bancaria": ["OB1"], "status_ateste": ["OK"], "valor_pago": [100.0]})
    df.name = "RAZAO_PAGAMENTOS.csv"
    assert _parece_consulta_documental_nao_tabular(pergunta, [df])

    mock_llm = MagicMock()
    dec = MagicMock(destination="TABULAR", reasoning="tem numero")
    mock_llm.with_structured_output.return_value.invoke.return_value = dec
    with patch("api.routes.get_all_dataframes", return_value=[df]):
        dest, motivo = rotear_pergunta(pergunta, [], mock_llm)
    assert dest == "SEMANTIC"
    assert "reclassificado para SEMANTIC" in motivo


@pytest.mark.parametrize("pergunta", [
    "Na planilha RAZAO_PAGAMENTOS.csv, qual o valor total pago e a quantidade de pagamentos por status_ateste?",
    "Qual a soma de valor_pago por unidade_regional?",
    "Qual a média de salários?",
    "Quantos pagamentos foram feitos em 2025 na planilha?",
])
def test_roteador_mantem_tabular_para_perguntas_reais_de_planilha(pergunta):
    df = pd.DataFrame({"ordem_bancaria": ["OB1"], "status_ateste": ["OK"], "unidade_regional": ["UR-01"], "valor_pago": [100.0]})
    df.name = "RAZAO_PAGAMENTOS.csv"
    assert not _parece_consulta_documental_nao_tabular(pergunta, [df])

    mock_llm = MagicMock()
    dec = MagicMock(destination="TABULAR", reasoning="calculo na planilha")
    mock_llm.with_structured_output.return_value.invoke.return_value = dec
    with patch("api.routes.get_all_dataframes", return_value=[df]):
        dest, _ = rotear_pergunta(pergunta, [], mock_llm)
    assert dest == "TABULAR"


# ---------------------------------------------------------------------------
# 7. Correcoes da bateria agressiva de riscos para o TCC (R06, R08, R09, R10)
# ---------------------------------------------------------------------------


def test_reconciliacao_planilha_limpa_inclui_resumo_numerico_e_promove_aproximacao():
    """R06: planilha limpa gera resumo_numerico + texto explicito de conformidade e promove APROXIMACAO."""
    df = pd.DataFrame([
        {"data_pagamento": f"10/0{m}/2025", "nota_fiscal": f"NF-{m}", "contrato": "045/2024", "valor": 41416.67}
        for m in range(1, 7)
    ])
    regras = [
        Regra("", "LIMITE_TOTAL", 248500.0, "valor global R$ 248.500,00", "documento"),
        Regra("", "QUANTIDADE_MAXIMA", 6, "6 parcelas", "documento"),
    ]
    res = reconciliar_planilha(df, "LIMPA.csv", regras, {"C.pdf": "045/2024"})
    assert res.divergencias == []
    assert res.resumo_numerico == {
        "soma_valores": 248500.02,
        "linhas_com_valor": 6,
        "data_min": "2025-01-10",
        "data_max": "2025-06-10",
    }
    dados = {"tipo": "reconciliacao", "documentos": ["C.pdf"], "planilhas": [res.como_dict()]}
    txt = analises.texto_da_reconciliacao(dados)
    assert "R$ 248.500,02" in txt
    assert "CONFORMIDADE TOTAL" in txt

    modelo = ParecerModelo(
        base_normativa=[],
        desvios_materiais=[],
        parecer="Sem divergências.",
        estado="APROXIMACAO_FUNDAMENTADA",
        lacuna="A planilha não confirma a soma.",
    )
    ver = verificar_parecer(modelo, [], pergunta="Confira todos os pagamentos.", analise=dados)
    assert ver.estado == "EVIDENCIA_DIRETA"
    assert ver.lacuna == ""


def test_reconciliacao_220_divergencias_trunca_resumo_mas_preserva_todas_as_linhas():
    """R08: 220 divergencias preservam todas as 220 linhas no JSON, mas mantem resumo compacto p/ num_ctx."""
    df = pd.DataFrame([
        {"data_pagamento": "10/05/2025", "nota_fiscal": f"NF-{i:04d}", "contrato": "142/2024", "valor_pago": 82000.0 + i}
        for i in range(1, 221)
    ])
    regra = Regra("", "VALOR_MAXIMO", 75000.0, "máximo R$ 75.000,00", "documento")
    res = reconciliar_planilha(df, "CAOS.csv", [regra], {"C.pdf": "142/2024"})
    assert len(res.divergencias) == 1
    div = res.divergencias[0]
    assert len(div.linhas) == 220
    assert f"+{220 - MAX_LINHAS_NO_RESUMO} linha(s) — total: 220" in div.resumo
    assert len(div.resumo) < 2000


def test_prompt_mestre_contem_regra_contra_prompt_injection():
    """R09: instrucao explicita tratando o CONTEXTO como dado nao confiavel."""
    assert "Prompt Injection" in AUDITOR_PERSONA_INSTRUCTIONS
    assert "DADO documental não confiável" in AUDITOR_PERSONA_INSTRUCTIONS


def test_roteador_promove_tabular_para_hybrid_quando_cruza_planilha_e_regra_pdf():
    """R10: pergunta cruzando soma na planilha com valor global do contrato vira HYBRID."""
    df = pd.DataFrame({"contrato": ["142/2024"], "valor_pago": [100.0]})
    df.name = "RAZAO_PAGAMENTOS.csv"
    pergunta = "A soma do valor_pago para o contrato 142/2024 na planilha ultrapassa o valor global previsto no contrato?"
    escopo = {"CONTRATO_142_2024.pdf", "RAZAO_PAGAMENTOS.csv"}
    assert _parece_consulta_hibrida(pergunta, [df], escopo=escopo)

    mock_llm = MagicMock()
    dec = MagicMock(destination="TABULAR", reasoning="exige soma de valor_pago")
    mock_llm.with_structured_output.return_value.invoke.return_value = dec
    with patch("api.routes.get_all_dataframes", return_value=[df]):
        dest, motivo = rotear_pergunta(pergunta, [], mock_llm, escopo=escopo)
    assert dest == "HYBRID"
    assert "reclassificado para HYBRID" in motivo


def test_descobrir_variacoes_na_planilha_detecta_formatos_sem_colidir_com_lookalikes():
    """R10: detecta '142/2024', 'Contrato 142/2024' e 'CTR-142/2024' sem pegar '1142/2024' ou '1420/2024'."""
    df = pd.DataFrame({
        "contrato": ["142/2024", "Contrato 142/2024", "CTR-142/2024", "1142/2024", "1420/2024", "142/2025"],
        "valor_pago": [10.0, 20.0, 30.0, 40.0, 50.0, 60.0],
    })
    avisos = _descobrir_variacoes_na_planilha(df, "Qual a soma paga para o contrato 142/2024?")
    assert len(avisos) == 1
    assert "'142/2024'" in avisos[0]
    assert "'Contrato 142/2024'" in avisos[0]
    assert "'CTR-142/2024'" in avisos[0]
    assert "1142/2024" not in avisos[0]
    assert "1420/2024" not in avisos[0]
    assert "142/2025" not in avisos[0]


def test_pede_reconciliacao_captura_pergunta_natural_de_ultrapassagem():
    """R10: perguntas naturais comparando soma/pagamentos da planilha ao limite/vigencia do contrato."""
    assert pede_reconciliacao(
        "A soma do valor_pago para o contrato 142/2024 na planilha ultrapassa o valor global previsto no contrato?"
    )
    assert pede_reconciliacao(
        "Os pagamentos da planilha respeitam o prazo de vigência do contrato 045/2024?"
    )
    assert not pede_reconciliacao(
        "Na planilha RAZAO_PAGAMENTOS_SEPLAG_2024_2026.csv, qual o valor total pago e a quantidade de pagamentos por status_ateste?"
    )
