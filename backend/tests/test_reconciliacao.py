"""
Diferencial #4 — reconciliação em lote e comparação documento-vs-documento.

O que precisa valer:
Planilha x documento
- as regras saem do TEXTO do documento (valor global, parcelas, vigência), cada
  uma com a frase de onde saiu; nenhuma regra é inventada;
- cada regra é aplicada a TODAS as linhas, por código: o gabarito plantado na
  planilha do corpus sai inteiro, com a linha do arquivo, e a linha de outro
  contrato fica fora (e é dita);
- a pergunta pode acrescentar um limite; a duplicidade é verificação do sistema;
- regra que a planilha não permite aplicar é dita, não pulada;
- o modelo não calcula: o resultado entra no prompt como fato apurado e cada
  divergência vira desvio do sistema com o trecho da cláusula conferido.
Documento x documento-modelo
- seções pareadas pelo título sem o ordinal; ausentes, adicionais e fora de
  ordem; número do modelo que o examinado não traz é divergência;
- reexecução no mesmo contexto refaz a mesma conferência.
"""
import io
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from ai_engine import analises
from data_processing.reconciliacao import (
    Regra, comparar_documentos, data_br, detectar_colunas, pede_comparacao, pede_reconciliacao, reais,
    reconciliar_planilha, regras_da_pergunta, regras_do_documento, secoes_do_documento, valor_br,
)
from data_processing.reproducibility import obter_dossie, reexecutar_consulta
from data_processing.unidades import unidades_do_texto, unidades_do_arquivo
from main import app
from tests.apoio_analises import (
    CONTRATO, EDITAL, MODELO, PAGAMENTOS, PLANILHA, RELATORIO, eventos_sse, llm_falso, montar_indice, saida_modelo,
)


def _df(linhas=PAGAMENTOS):
    texto = "\n".join(",".join(l) for l in linhas)
    df = pd.read_csv(io.StringIO(texto))
    df.name = PLANILHA
    return df


# ---------------------------------------------------------------- números


def test_numeros_e_datas_brasileiros():
    assert valor_br("R$ 41.416,67") == valor_br("41416.67") == valor_br(41416.67) == 41416.67
    assert valor_br("1,234.50") == 1234.5 and valor_br("abc") is None and valor_br(float("nan")) is None
    assert data_br("15/01/2026").isoformat() == "2026-01-15" and data_br("2026-01-15").day == 15
    assert data_br("31/02/2025") is None
    assert reais(293500.02) == "R$ 293.500,02"


# ---------------------------------------------------------------- o pedido


@pytest.mark.parametrize("pergunta", [
    "Confira todos os pagamentos da planilha contra o contrato 045/2024.",
    "Reconcilie a planilha de pagamentos com o contrato.",
    "Quais pagamentos divergem do contrato?",
    "Verifique cada lançamento de acordo com as cláusulas do contrato.",
])
def test_pede_reconciliacao(pergunta):
    assert pede_reconciliacao(pergunta)


@pytest.mark.parametrize("pergunta", [
    "Qual é o valor global do contrato 045/2024?",
    "Qual o total pago na planilha?",
    "Qual percentual de garantia de execução o contrato 045/2024 exige?",
])
def test_pergunta_comum_nao_pede_reconciliacao(pergunta):
    assert not pede_reconciliacao(pergunta) and not pede_comparacao(pergunta)


# ---------------------------------------------------------------- regras do documento


def test_regras_saem_do_texto_do_contrato_com_a_frase(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [CONTRATO])
    regras = {r.tipo: r for r in regras_do_documento(unidades_do_arquivo(CONTRATO))}
    assert set(regras) == {"LIMITE_TOTAL", "QUANTIDADE_MAXIMA", "DATA_FINAL", "VALOR_DA_PARCELA"}
    assert regras["LIMITE_TOTAL"].parametro == 248500.0 and regras["QUANTIDADE_MAXIMA"].parametro == 6
    assert regras["DATA_FINAL"].parametro == "2025-12-31"
    assert regras["VALOR_DA_PARCELA"].parametro == 41416.67
    assert "R$ 248.500,00" in regras["LIMITE_TOTAL"].trecho and regras["LIMITE_TOTAL"].rotulo == "CLÁUSULA SEGUNDA - DO VALOR"
    assert "vigência até 31/12/2025" in regras["DATA_FINAL"].trecho


def test_documento_sem_regra_nao_inventa_regra(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [EDITAL, MODELO])
    assert regras_do_documento(unidades_do_arquivo(EDITAL)) == []
    assert regras_do_documento(unidades_do_arquivo(MODELO)) == []


def test_parcelas_explicitas_e_valor_maximo():
    us = unidades_do_texto("C.pdf", {1: "CLÁUSULA SEGUNDA - DO VALOR\nO pagamento será feito em 3 (três) parcelas de R$ 1.000,00, "
                                        "e nenhum pagamento poderá exceder R$ 1.500,00. Vigência a partir de 01/02/2025."})
    tipos = {r.tipo: r.parametro for r in regras_do_documento(us)}
    assert tipos == {"QUANTIDADE_MAXIMA": 3, "VALOR_DA_PARCELA": 1000.0, "VALOR_MAXIMO": 1500.0, "DATA_INICIAL": "2025-02-01"}


# ---------------------------------------------------------------- a planilha


def test_colunas_reconhecidas_pelo_nome_e_pelo_conteudo():
    assert detectar_colunas(_df()) == {"valor": "valor", "data": "data_pagamento", "id": "nota_fiscal", "contrato": "contrato"}


def test_gabarito_da_planilha_sai_inteiro(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [CONTRATO])
    regras = regras_do_documento(unidades_do_arquivo(CONTRATO))
    r = reconciliar_planilha(_df(), PLANILHA, regras, {CONTRATO: "045/2024"})
    assert (r.linhas_total, r.linhas_verificadas) == (8, 7)
    assert r.filtro["linhas_excluidas_numeros"] == [5]
    divergencias = {d.regra.tipo: [l.numero for l in d.linhas] for d in r.divergencias}
    assert divergencias == {
        "LIMITE_TOTAL": [8, 9],       # a soma passa de R$ 248.500,00 no pagamento da linha 8
        "QUANTIDADE_MAXIMA": [9],     # o 7º pagamento de 6 parcelas
        "DATA_FINAL": [9],            # 15/01/2026, depois da vigência
        "VALOR_DA_PARCELA": [4],      # R$ 45.000,00
        "DUPLICIDADE": [6, 7],        # NF-1004 duas vezes
    }
    total = next(d for d in r.divergencias if d.regra.tipo == "LIMITE_TOTAL")
    assert "R$ 293.500,02" in total.resumo and "R$ 45.000,02 acima" in total.resumo
    assert next(x for x in r.regras if x.tipo == "DUPLICIDADE").origem == "sistema"


def test_planilha_sem_divergencia_nao_inventa_divergencia(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [CONTRATO])
    limpa = [PAGAMENTOS[0]] + [(f"10/0{m}/2025", f"NF-{m}", "045/2024", "41416.67") for m in range(1, 7)]
    r = reconciliar_planilha(_df(limpa), PLANILHA, regras_do_documento(unidades_do_arquivo(CONTRATO)), {CONTRATO: "045/2024"})
    assert r.divergencias == [] and r.linhas_verificadas == 6


def test_limite_da_pergunta_e_regra_que_a_planilha_nao_permite():
    (r,) = regras_da_pergunta("Quais pagamentos acima de R$ 42.000,00 divergem do contrato?")
    assert (r.tipo, r.parametro, r.origem) == ("VALOR_MAXIMO", 42000.0, "pergunta")
    sem_data = _df([("nota", "valor")] + [(f"NF-{i}", "100") for i in range(3)])
    res = reconciliar_planilha(sem_data, PLANILHA, [Regra("", "DATA_FINAL", "2025-12-31", "vigência", "documento")], {})
    assert res.nao_aplicadas == [{"regra": "R1", "tipo": "DATA_FINAL", "motivo": "a planilha não tem coluna de data reconhecível"}]


# ---------------------------------------------------------------- a rota


def test_rota_reconcilia_sem_o_modelo_calcular(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [CONTRATO, EDITAL], planilha=True)
    llm = llm_falso(saida_modelo("Cinco regras divergem.", base=[(
        "RESULTADO_DA_RECONCILIACAO", 0, "R4 Valor da parcela", "parcela")],
        desvios=[("NAO_CONFORMIDADE", "Parcela divergente.", "RESULTADO_DA_RECONCILIACAO", 0, "R4 Valor da parcela")]))
    with patch("api.routes.get_llm", return_value=llm), patch("api.routes.run_tabular_query") as pandas:
        r = TestClient(app).post("/api/chat", json={
            "question": "Confira todos os pagamentos da planilha contra o contrato 045/2024.",
            "documentos": [CONTRATO, EDITAL, PLANILHA]}).json()
    assert not pandas.called and not llm.with_structured_output.called
    p = r["parecer"]
    achados = [d for d in p["desvios_materiais"] if d["tipo"] == "DIVERGENCIA_RECONCILIACAO"]
    assert len(achados) == 5 and all(d["origem"] == "sistema" for d in achados)
    da_clausula = [d for d in achados if d["arquivo"] == CONTRATO]
    assert len(da_clausula) == 4 and all(d["verificacao"]["situacao"] == "conferido" for d in da_clausula)
    assert any(d["arquivo"] == PLANILHA and "NF-1004 nas linhas 6, 7" in d["descricao"] for d in achados)
    # o desvio do modelo que só repete o resultado sai; o achado do sistema fica
    assert not [d for d in p["desvios_materiais"] if d["origem"] == "modelo"]
    assert p["base_normativa"][0]["verificacao"]["situacao"] == "conferido"
    assert "## Reconciliação em lote" in r["answer"] and "7 de 8 linhas conferidas" in r["answer"]
    dossie = obter_dossie(r["query_id"])
    assert dossie.destination == "HYBRID" and "RECONCILIAÇÃO EM LOTE" in dossie.system_prompt
    assert "nunca refaça a conta" in dossie.system_prompt
    rel = reexecutar_consulta(r["query_id"], modo="mesmo_contexto", llm=llm)
    assert rel.status_determinismo == "determinismo_estrito"


def test_sem_planilha_na_auditoria_segue_a_consulta_comum(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [CONTRATO])
    assert analises.preparar_analise("Confira todos os pagamentos da planilha contra o contrato 045/2024.", [CONTRATO]) is None


# ---------------------------------------------------------------- documento x documento-modelo


def test_secoes_pareadas_pelo_titulo_sem_o_ordinal():
    modelo = unidades_do_texto("M.pdf", {1: "MINUTA DE CONTRATO\nCLÁUSULA QUINTA - DA GARANTIA\nGarantia de 10% (dez por cento) do valor."})
    exam = unidades_do_texto("C.pdf", {1: "CONTRATO Nº 1/2024\nCLÁUSULA SEXTA - DA GARANTIA\nGarantia de 5% (cinco por cento) do valor."})
    c = comparar_documentos(modelo, exam, "M.pdf", "C.pdf")
    (par,) = c.pares
    assert par.modelo.titulo.startswith("CLÁUSULA QUINTA") and par.examinado.titulo.startswith("CLÁUSULA SEXTA")
    assert par.numeros_ausentes == ["10%"]
    # o mesmo ordinal com outro assunto não é o par: o assunto é que identifica a cláusula
    modelo = unidades_do_texto("M.pdf", {1: "MINUTA\nCLÁUSULA DÉCIMA PRIMEIRA - DO PAGAMENTO\nPagamento mensal."})
    exam = unidades_do_texto("C.pdf", {1: "CONTRATO\nCLÁUSULA DÉCIMA PRIMEIRA - DA RESCISÃO\nRescisão unilateral.\n"
                                          "CLÁUSULA SEGUNDA - DO PAGAMENTO\nPagamento mensal."})
    c = comparar_documentos(modelo, exam, "M.pdf", "C.pdf")
    assert [(p.modelo.titulo, p.examinado.titulo) for p in c.pares] == [
        ("CLÁUSULA DÉCIMA PRIMEIRA - DO PAGAMENTO", "CLÁUSULA SEGUNDA - DO PAGAMENTO")]
    assert [s.titulo for s in c.adicionais] == ["CLÁUSULA DÉCIMA PRIMEIRA - DA RESCISÃO"]


def test_gabarito_relatorio_contra_o_modelo(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [MODELO, RELATORIO])
    preambulo, secoes = secoes_do_documento(unidades_do_arquivo(MODELO))
    assert preambulo.titulo.startswith("MODELO DE RELATÓRIO") and len(secoes) == 6
    c = comparar_documentos(unidades_do_arquivo(MODELO), unidades_do_arquivo(RELATORIO), MODELO, RELATORIO)
    assert [s.titulo for s in c.ausentes] == ["3. PRINCIPAIS ASSUNTOS DE AUDITORIA"]
    assert [s.titulo for s in c.adicionais] == ["5. OUTROS ASSUNTOS"]
    assert len(c.pares) == 5 and not any(p.fora_de_ordem for p in c.pares)
    assert not any(p.numeros_ausentes for p in c.pares)


def test_secao_fora_da_ordem_do_modelo():
    modelo = unidades_do_texto("M.pdf", {1: "M\n1. OPINIÃO\nTexto a.\n2. BASE\nTexto b.\n3. ASSINATURA\nTexto c."})
    exam = unidades_do_texto("E.pdf", {1: "E\n1. ASSINATURA\nTexto c.\n2. OPINIÃO\nTexto a.\n3. BASE\nTexto b."})
    c = comparar_documentos(modelo, exam, "M.pdf", "E.pdf")
    assert [p.modelo.titulo for p in c.pares if p.fora_de_ordem] == ["3. ASSINATURA"]


def test_rota_compara_e_destaca_a_secao_ausente_no_modelo(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [MODELO, RELATORIO, CONTRATO])
    llm = llm_falso(saida_modelo("O relatório não segue o modelo: falta a seção de principais assuntos."))
    with patch("api.routes.get_llm", return_value=llm):
        r = TestClient(app).post("/api/chat/stream", json={
            "question": "Compare o relatório de auditoria 2024 com o modelo de relatório, seção a seção.",
            "documentos": [MODELO, RELATORIO, CONTRATO]})
    final = eventos_sse(r.text)[-1]
    p = final["parecer"]
    assert p["analise"]["tipo"] == "comparacao"
    (ausente,) = [d for d in p["desvios_materiais"] if d["tipo"] == "SECAO_AUSENTE"]
    assert ausente["arquivo"] == MODELO and ausente["verificacao"]["situacao"] == "conferido"
    assert ausente["trecho_citado"].startswith("3. PRINCIPAIS ASSUNTOS DE AUDITORIA")
    assert any("que o modelo não tem" in a and "5. OUTROS ASSUNTOS" in a for a in p["ajustes"])
    assert "## Comparação com o documento-modelo" in final["answer"]
    rel = reexecutar_consulta(final["query_id"], modo="mesmo_contexto", llm=llm)
    assert rel.status_determinismo == "determinismo_estrito"


def test_comparar_sem_saber_qual_e_o_modelo_o_sistema_pergunta(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [CONTRATO, RELATORIO])
    a = analises.preparar_analise("Compare o contrato 045/2024 com o relatório de auditoria 2024.", [CONTRATO, RELATORIO])
    assert a.sem_modelo is not None and "mesmo papel" in a.sem_modelo.parecer


def test_divergencia_repetida_com_o_trecho_da_clausula_sai_e_a_lista_fica_sob_a_conclusao(tmp_path, monkeypatch):
    """Validação ao vivo, 21/11/2026: as 4 regras divergentes viraram 4 NAO_CONFORMIDADE do modelo com o trecho
    da cláusula, e a conclusão omitiu a duplicidade da NF-1004."""
    montar_indice(tmp_path, monkeypatch, [CONTRATO], planilha=True)
    clausula = ("O valor global do presente contrato é de R$ 248.500,00 (duzentos e quarenta e oito mil e quinhentos "
                "reais), a ser pago em 6 (seis) parcelas mensais iguais e sucessivas")
    llm = llm_falso(saida_modelo("A soma excede o valor global e há mais de 6 pagamentos.", desvios=[
        ("NAO_CONFORMIDADE", "A soma dos 7 pagamentos excede o valor global do contrato.", CONTRATO, 1, clausula),
        ("NAO_CONFORMIDADE", "Há um pagamento após a vigência.", "", 0, "")]))
    with patch("api.routes.get_llm", return_value=llm):
        p = TestClient(app).post("/api/chat", json={"question": "Confira todos os pagamentos da planilha contra o contrato 045/2024.",
                                                    "documentos": [CONTRATO, PLANILHA]}).json()["parecer"]
    assert {d["origem"] for d in p["desvios_materiais"]} == {"sistema"}
    assert p["ajustes"][0].startswith(f"Reconciliação conferida pelo sistema em {PLANILHA} (7 linhas): R1 limite total (linhas 8, 9)")
    assert "R5 duplicidade (linhas 6, 7)" in p["ajustes"][0]


def test_desvio_do_modelo_que_repete_a_secao_ausente_sai(tmp_path, monkeypatch):
    montar_indice(tmp_path, monkeypatch, [MODELO, RELATORIO])
    llm = llm_falso(saida_modelo("Falta a seção 3.", desvios=[
        ("NAO_CONFORMIDADE", "A seção 3 do modelo não consta no relatório.", MODELO, 1,
         "3. PRINCIPAIS ASSUNTOS DE AUDITORIA O relatório deve descrever os principais assuntos de auditoria"),
        ("NAO_CONFORMIDADE", "A base para opinião não declara a independência.", RELATORIO, 1,
         "Nossa auditoria foi conduzida de acordo com as normas brasileiras e internacionais de auditoria.")]))
    with patch("api.routes.get_llm", return_value=llm):
        p = TestClient(app).post("/api/chat", json={"question": "Compare o relatório de auditoria 2024 com o modelo de relatório, seção a seção.",
                                                    "documentos": [MODELO, RELATORIO]}).json()["parecer"]
    tipos = [(d["tipo"], d["origem"]) for d in p["desvios_materiais"]]
    # a repetição sai; a não conformidade de CONTEÚDO, com trecho do examinado, fica
    assert tipos == [("NAO_CONFORMIDADE", "modelo"), ("SECAO_AUSENTE", "sistema")]
