"""
Diferencial #2 — vigência temporal: a situação de cada documento NA DATA da transação.

O que precisa valer, e que antes era só um schema gravado e nunca lido:
- a situação é calculada na consulta, contra uma data de referência, e não
  copiada do `status_vigencia` gravado na ingestão (que é uma foto);
- "indeterminado" é resposta válida: só se afirma revogado/encerrado/ainda não
  vigente quando o documento (ou a norma que o revogou) deixa isso estabelecido
  para aquela data;
- norma revogada vira desvio, em código, quer o modelo lembre ou não, com o
  trecho do próprio documento conferido (e destacável no PDF);
- com a norma que a substituiu no acervo, o sistema traz a versão em vigor ao
  contexto;
- a reexecução usa a MESMA data de referência da consulta original.
"""
import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

from ai_engine.parecer import (
    DesvioModelo,
    ParecerModelo,
    TrechoContexto,
    renderizar_markdown,
    verificar_parecer,
)
from ai_engine.prompts import bloco_alerta_vigencia
from core.config import settings
from data_processing import vigencia, vigencia_acervo
from data_processing.metadata_extractor import extrair_metadados_documento, extrair_vigencia, parse_data
from data_processing.reproducibility import obter_dossie, reexecutar_consulta
from data_processing.vector_ops import PersistentDocStore, Recuperacao
from data_processing.vigencia import (
    AINDA_NAO_VIGENTE,
    ENCERRADO,
    INDETERMINADO,
    ORIGEM_HOJE,
    ORIGEM_PARAMETRO,
    ORIGEM_PERGUNTA,
    REVOGADO,
    VIGENTE,
    ContextoVigencia,
    DataReferencia,
    avaliar_documento,
    chave_norma,
    data_de_referencia,
    e_aviso,
    e_desvio,
    identidade_do_documento,
    mesma_norma,
    trecho_da_vigencia,
)
from main import app
from tests.apoio import parecer_json, recuperacao

# O `conftest` troca o registro por um vazio em todo teste; quem testa o
# registro de verdade precisa do original, guardado antes de qualquer teste.
REGISTRO_REAL = vigencia_acervo._registro

HOJE = date(2026, 11, 17)


def ref(iso: str, origem: str = ORIGEM_PERGUNTA) -> DataReferencia:
    return DataReferencia(date.fromisoformat(iso), origem)


RES_1203 = (
    "RESOLUÇÃO CFC Nº 1.203/2009\n"
    "Aprova a NBC TA 200. Revogada pela Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020.\n"
    "Art. 1º Fica aprovada a NBC TA 200, que trata dos objetivos gerais do auditor independente.\n"
    "Art. 3º Esta Resolução entra em vigor em 1º de janeiro de 2010."
)
RES_1599 = (
    "RESOLUÇÃO CFC Nº 1.599/2020\n"
    "Aprova a NBC TA 200 (R1) e revoga a Resolução CFC nº 1.203/2009. Publicada em 15 de março de 2020.\n"
    "Art. 1º Fica aprovada a NBC TA 200 (R1), que trata dos objetivos gerais do auditor independente.\n"
    "Art. 2º Esta Resolução entra em vigor em 1º de abril de 2020."
)
CONTRATO = (
    "CONTRATO ADMINISTRATIVO Nº 045/2024\n"
    "Firmado com fundamento na Lei nº 14.133/2021 e no Edital de Pregão Eletrônico nº 12/2024.\n"
    "CLÁUSULA PRIMEIRA - DO OBJETO. Serviços de auditoria independente.\n"
    "CLÁUSULA TERCEIRA - DA VIGÊNCIA. O prazo de vigência até 31/12/2025, contado da assinatura."
)


def _doc(nome: str, texto: str, pagina: int = 1) -> Document:
    meta = extrair_metadados_documento(texto, nome)
    meta.update({"nome_arquivo": nome, "pagina": pagina, "pagina_inicial": pagina, "pagina_final": pagina})
    return Document(page_content=f"--- [Documento: {nome} | Página: {pagina}] ---\n{texto}", metadata=meta)


# ---------------------------------------------------------------- extrator


def test_data_com_marco_e_reconhecida():
    # o corpus tem "15 de março de 2020": as chaves de MESES não têm cedilha
    assert parse_data("publicada em 15 de março de 2020") == "2020-03-15"
    assert parse_data("1º de abril de 2021") == "2021-04-01"
    assert parse_data("3 de MARÇO de 2024") == "2024-03-03"


def test_extrator_grava_a_data_da_revogacao_declarada_no_documento():
    v = extrair_vigencia(RES_1203)
    assert v["status_vigencia"] == "revogado"
    assert v["revogado_por"] == "Resolução CFC nº 1.599/2020"
    assert v["data_revogacao"] == "2020-03-15"
    assert v["vigencia_inicio"] == "2010-01-01"


def test_extrator_sem_data_na_frase_deixa_a_data_da_revogacao_vazia():
    v = extrair_vigencia("RESOLUÇÃO Nº 10/2001\nRevogada pela Resolução nº 20/2005.\nArt. 1º Texto.")
    assert v["status_vigencia"] == "revogado" and v["data_revogacao"] == ""


def test_revogacao_de_um_artigo_nao_revoga_o_documento():
    # "(Revogado pela Lei X)" dentro do articulado é revogação PARCIAL
    texto = (
        "LEI Nº 8.000/1990\nDispõe sobre contratações.\n"
        "Art. 1º Esta Lei entra em vigor na data de sua publicação.\n"
        "Art. 5º (Revogado pela Lei nº 12.345, de 3 de maio de 2010).\n"
    )
    v = extrair_vigencia(texto)
    assert v["status_vigencia"] != "revogado" and v["revogado_por"] == "" and v["data_revogacao"] == ""


def test_aviso_de_revogacao_no_cabecalho_sem_estrutura_ainda_vale():
    v = extrair_vigencia("Portaria nº 5/2015. (Revogada pela Portaria nº 9/2019)\nDispõe sobre diárias.")
    assert v["status_vigencia"] == "revogado" and v["revogado_por"] == "Portaria nº 9/2019"


# ---------------------------------------------------------------- data de referência


def test_data_da_pergunta_ancorada_vira_a_referencia():
    r = data_de_referencia("Qual norma valia em 10/05/2019 para o rodízio?", hoje=HOJE)
    assert (r.iso, r.origem, r.informada) == ("2019-05-10", ORIGEM_PERGUNTA, True)
    r = data_de_referencia("A transação, na data de 3 de março de 2020, seguiu a norma?", hoje=HOJE)
    assert r.iso == "2020-03-03" and r.origem == ORIGEM_PERGUNTA


def test_data_solta_na_pergunta_nao_e_a_data_da_transacao():
    # "vigência até 31/12/2025" é o OBJETO da pergunta
    r = data_de_referencia("O contrato tem vigência até 31/12/2025?", hoje=HOJE)
    assert (r.iso, r.origem, r.informada) == (HOJE.isoformat(), ORIGEM_HOJE, False)


def test_mais_de_uma_data_e_ambigua_e_cai_em_hoje_com_nota():
    r = data_de_referencia("Em 01/02/2019 e em 05/06/2020 valia a mesma regra?", hoje=HOJE)
    assert r.origem == ORIGEM_HOJE and "mais de uma data" in r.nota


def test_data_impossivel_na_pergunta_e_ignorada():
    assert data_de_referencia("Em 31/02/2024, valia?", hoje=HOJE).origem == ORIGEM_HOJE


def test_parametro_do_cliente_prevalece_sobre_a_pergunta():
    r = data_de_referencia("Em 10/05/2019 valia?", informada="2018-01-02", hoje=HOJE)
    assert (r.iso, r.origem) == ("2018-01-02", ORIGEM_PARAMETRO)


def test_parametro_invalido_e_ignorado_e_dito():
    r = data_de_referencia("Valia?", informada="ontem", hoje=HOJE)
    assert r.origem == ORIGEM_HOJE and "não é uma data válida" in r.nota


def test_requisicao_rejeita_data_de_referencia_invalida():
    res = TestClient(app).post("/api/chat", json={"question": "x", "data_referencia": "2024-13-45"})
    assert res.status_code == 422


# ---------------------------------------------------------------- identidade das normas


def test_chave_da_norma_ignora_ponto_de_milhar_e_acento():
    assert chave_norma("Resolução CFC nº 1.599/2020") == ("resolucao", "1599", "2020")
    assert chave_norma("RESOLUCAO CFC 1599/2020") == ("resolucao", "1599", "2020")
    assert chave_norma("Lei nº 14.133, de 1º de abril de 2021") == ("lei", "14133", "")


def test_mesma_norma_exige_tipo_e_numero_e_ano_quando_ha_dos_dois():
    a = chave_norma("Resolução CFC nº 1.599/2020")
    assert mesma_norma(a, chave_norma("Resolução 1599/2020"))
    assert not mesma_norma(a, chave_norma("Resolução CFC nº 1.599/2019"))
    assert not mesma_norma(a, chave_norma("Portaria nº 1.599/2020"))
    assert not mesma_norma(a, None)


def test_identidade_vem_do_titulo_e_so_para_documento_normativo():
    assert identidade_do_documento("x.pdf", RES_1203, "resolucao") == ("resolucao", "1203", "2009")
    # o contrato cita a Lei 14.133/2021, mas não É a Lei 14.133/2021: sem tipo
    # normativo não há identidade (é o que impede "revogado pela Lei 14.133" de
    # apontar para o primeiro contrato do acervo que a cite)
    assert identidade_do_documento("CONTRATO_045_2024.pdf", CONTRATO, "contrato") is None
    assert identidade_do_documento("EDITAL_PREGAO_12_2024.pdf", CONTRATO, "edital") is None


def test_identidade_cai_no_nome_do_arquivo_quando_o_titulo_nao_diz():
    assert identidade_do_documento("RESOLUCAO_CFC_1203_2009.pdf", "texto sem título", "resolucao") == \
        ("resolucao", "1203", "2009")


def test_identidade_ignora_norma_de_outro_tipo_no_titulo():
    # a Resolução que cita a Lei no cabeçalho continua sendo a Resolução
    cab = "RESOLUÇÃO CFC Nº 1.599/2020 — regulamenta a Lei nº 14.133/2021"
    assert identidade_do_documento("r.pdf", cab, "resolucao") == ("resolucao", "1599", "2020")


# ---------------------------------------------------------------- situação na data


META_REVOGADA = {
    "status_vigencia": "revogado", "revogado_por": "Resolução CFC nº 1.599/2020",
    "vigencia_inicio": "2010-01-01", "data_revogacao": "2020-03-15",
}


@pytest.mark.parametrize("data, situacao", [
    ("2009-12-31", AINDA_NAO_VIGENTE),   # antes de entrar em vigor
    ("2010-01-01", VIGENTE),             # no primeiro dia
    ("2015-06-01", VIGENTE),             # a norma que valia na época
    ("2020-03-14", VIGENTE),             # véspera da revogação
    ("2020-03-15", REVOGADO),            # no dia
    ("2026-11-17", REVOGADO),
])
def test_norma_revogada_pela_data_declarada_no_documento(data, situacao):
    assert avaliar_documento("R.pdf", META_REVOGADA, ref(data)).situacao == situacao


def test_inicio_de_vigencia_da_sucessora_no_acervo_e_a_fronteira():
    suc = ("R1599.pdf", {"vigencia_inicio": "2020-04-01", "data_publicacao": "2020-03-15"})
    # entre a publicação da revogadora e o início dela, a antiga ainda vale
    assert avaliar_documento("R.pdf", META_REVOGADA, ref("2020-03-20"), sucessora=suc).situacao == VIGENTE
    item = avaliar_documento("R.pdf", META_REVOGADA, ref("2020-04-01"), sucessora=suc)
    assert item.situacao == REVOGADO and item.sucessora == "R1599.pdf" and "norma revogadora" in item.motivo
    # o arquivo da sucessora aparece UMA vez na descrição (na tela vinha duas)
    assert vigencia.descrever(item, ref("2020-04-01")).count("R1599.pdf") == 1


def test_so_o_ano_da_revogadora_decide_antes_e_depois_mas_nao_no_proprio_ano():
    meta = {"status_vigencia": "revogado", "revogado_por": "Resolução CFC nº 1.599/2020", "vigencia_inicio": "2010-01-01"}
    assert avaliar_documento("R.pdf", meta, ref("2019-12-31")).situacao == VIGENTE
    meio = avaliar_documento("R.pdf", meta, ref("2020-06-01"))
    assert meio.situacao == INDETERMINADO and meio.incerto and "sem a data exata" in meio.motivo
    assert avaliar_documento("R.pdf", meta, ref("2021-01-01")).situacao == REVOGADO


def test_revogada_sem_data_nem_ano_so_se_afirma_para_hoje():
    meta = {"status_vigencia": "revogado", "revogado_por": "a Lei Y", "vigencia_inicio": "2010-01-01"}
    assert avaliar_documento("R.pdf", meta, ref("2026-11-17", ORIGEM_HOJE)).situacao == REVOGADO
    informada = avaliar_documento("R.pdf", meta, ref("2015-01-01", ORIGEM_PERGUNTA))
    assert informada.situacao == INDETERMINADO and informada.incerto


def test_contrato_vencido_o_que_o_status_gravado_nao_sabia():
    meta = {"status_vigencia": "vigente", "vigencia_inicio": "2024-01-10", "vigencia_fim": "2025-12-31"}
    assert avaliar_documento("C.pdf", meta, ref("2025-12-31")).situacao == VIGENTE
    item = avaliar_documento("C.pdf", meta, ref("2026-01-01"))
    assert item.situacao == ENCERRADO and "31/12/2025" in item.motivo


def test_so_o_fim_conhecido_nao_prova_vigencia_antes_dele():
    meta = {"status_vigencia": "indeterminado", "vigencia_fim": "2025-12-31"}
    assert avaliar_documento("C.pdf", meta, ref("2025-06-01")).situacao == INDETERMINADO
    assert avaliar_documento("C.pdf", meta, ref("2026-01-01")).situacao == ENCERRADO


def test_publicacao_sem_inicio_de_vigencia_tambem_barra_data_anterior():
    meta = {"status_vigencia": "indeterminado", "data_publicacao": "2024-02-03"}
    item = avaliar_documento("E.pdf", meta, ref("2024-01-01"))
    assert item.situacao == AINDA_NAO_VIGENTE and "publicado" in item.motivo


def test_documento_sem_nenhum_dado_de_vigencia_e_indeterminado_e_mudo():
    for meta in ({}, {"status_vigencia": "indeterminado"}, None, {"vigencia_inicio": "não é data"}):
        item = avaliar_documento("D.pdf", meta, ref("2024-01-01"))
        assert item.situacao == INDETERMINADO and not item.incerto and not item.achado


def test_politica_desvio_ou_aviso():
    hoje = ref("2026-11-17", ORIGEM_HOJE)
    dada = ref("2026-11-17", ORIGEM_PERGUNTA)
    revogado = avaliar_documento("R.pdf", META_REVOGADA, hoje)
    vencido = avaliar_documento("C.pdf", {"vigencia_inicio": "2024-01-10", "vigencia_fim": "2025-12-31"}, hoje)
    # norma revogada é sempre desvio; prazo vencido só quando alguém disse a data
    assert e_desvio(revogado, hoje) and e_desvio(revogado, dada)
    assert not e_desvio(vencido, hoje) and e_aviso(vencido, hoje)
    assert e_desvio(vencido, dada) and not e_aviso(vencido, dada)
    vigente = avaliar_documento("R.pdf", META_REVOGADA, ref("2015-01-01"))
    assert not e_desvio(vigente, dada) and not e_aviso(vigente, dada)


# ---------------------------------------------------------------- trecho do documento


def test_trecho_e_a_frase_da_revogacao_desta_norma_sem_o_resto():
    texto = (
        "--- [Documento: R.pdf | Página: 1] ---\n"
        "Aprova a NBC TA 200. Revogada pela Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020.\n"
        "Art. 1º Fica aprovada a NBC TA 200.\n"
    )
    item = avaliar_documento("R.pdf", META_REVOGADA, ref("2021-01-01"))
    assert trecho_da_vigencia(texto, item) == \
        "Revogada pela Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020."


def test_trecho_nao_confunde_revogacao_parcial_com_a_do_documento():
    texto = "Art. 4º (Revogado pela Lei nº 777/2001).\nRevogada pela Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020."
    item = avaliar_documento("R.pdf", META_REVOGADA, ref("2021-01-01"))
    assert trecho_da_vigencia(texto, item).startswith("Revogada pela Resolução CFC nº 1.599/2020")
    assert trecho_da_vigencia("Art. 4º (Revogado pela Lei nº 777/2001).", item) == ""


def test_trecho_aguenta_a_frase_quebrada_no_meio_como_o_pdf_quebra():
    # o texto de verdade do índice (validação ao vivo, 17/11/2026): "nº" e "1.599/2020" em linhas diferentes
    texto = (
        "Auditoria em Conformidade com Normas de Auditoria. Revogada pela Resolução CFC nº\n"
        "1.599/2020, publicada em 15 de março de 2020.\n"
        "Art. 1º Fica aprovada a NBC TA 200, que trata dos objetivos gerais do auditor\n"
    )
    item = avaliar_documento("R.pdf", META_REVOGADA, ref("2021-01-01"))
    assert trecho_da_vigencia(texto, item) == \
        "Revogada pela Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020."


def test_trecho_nao_atravessa_a_marca_de_pagina_para_tras():
    """Validação na tela (D): o título da cláusula no pé da p. 1 entrava no trecho e o leitor destacava o título."""
    texto = (
        "--- [Documento: C.pdf | Página: 1] ---\nconformidade dos atos de gestão.\nCLÁUSULA TERCEIRA - DA VIGÊNCIA\n\n"
        "--- [Documento: C.pdf | Página: 2] ---\nO prazo de vigência até 31/12/2025, contado da data de assinatura.\n"
    )
    item = avaliar_documento("C.pdf", {"vigencia_inicio": "2024-01-10", "vigencia_fim": "2025-12-31"}, ref("2026-02-01"))
    assert trecho_da_vigencia(texto, item) == "O prazo de vigência até 31/12/2025, contado da data de assinatura."


def test_trecho_do_prazo_encerrado_vem_da_clausula_com_a_mesma_data():
    texto = "CLÁUSULA TERCEIRA - DA VIGÊNCIA. O prazo de vigência até 31/12/2025, contado da assinatura. Outra frase."
    item = avaliar_documento("C.pdf", {"vigencia_inicio": "2024-01-10", "vigencia_fim": "2025-12-31"}, ref("2026-02-01"))
    assert trecho_da_vigencia(texto, item) == "O prazo de vigência até 31/12/2025, contado da assinatura."
    assert trecho_da_vigencia("O prazo de vigência até 30/06/2027, contado da assinatura.", item) == ""


# ---------------------------------------------------------------- o acervo


@pytest.fixture
def acervo(tmp_path, monkeypatch):
    """Um docstore de verdade com a norma antiga, a que a revogou e um contrato."""
    store = PersistentDocStore(str(tmp_path / "pais"))
    docs = {
        "RESOLUCAO_CFC_1203_2009.pdf": _doc("RESOLUCAO_CFC_1203_2009.pdf", RES_1203),
        "RESOLUCAO_CFC_1599_2020.pdf": _doc("RESOLUCAO_CFC_1599_2020.pdf", RES_1599),
        "CONTRATO_045_2024.pdf": _doc("CONTRATO_045_2024.pdf", CONTRATO),
    }
    store.mset([(f"pai{i}", d) for i, d in enumerate(docs.values())])
    monkeypatch.setattr(vigencia_acervo, "_docstore", lambda: store)
    monkeypatch.setattr(vigencia_acervo, "_registro", REGISTRO_REAL)
    monkeypatch.setitem(vigencia_acervo._cache, "carimbo", None)
    return docs


def test_metadados_do_corpus_de_teste_sao_os_esperados(acervo):
    antiga = acervo["RESOLUCAO_CFC_1203_2009.pdf"].metadata
    assert (antiga["status_vigencia"], antiga["data_revogacao"], antiga["tipo_documento"]) == \
        ("revogado", "2020-03-15", "resolucao")
    nova = acervo["RESOLUCAO_CFC_1599_2020.pdf"].metadata
    assert (nova["status_vigencia"], nova["vigencia_inicio"], nova["data_publicacao"]) == \
        ("vigente", "2020-04-01", "2020-03-15")
    assert acervo["CONTRATO_045_2024.pdf"].metadata["vigencia_fim"] == "2025-12-31"


def test_registro_sabe_quem_e_cada_norma_e_o_contrato_nao_e_a_lei(acervo):
    registro = vigencia_acervo._registro()
    assert registro["RESOLUCAO_CFC_1203_2009.pdf"].identidade == ("resolucao", "1203", "2009")
    assert registro["RESOLUCAO_CFC_1599_2020.pdf"].identidade == ("resolucao", "1599", "2020")
    assert registro["CONTRATO_045_2024.pdf"].identidade is None


def test_registro_recalcula_a_data_da_revogacao_de_documento_indexado_antes_dela(tmp_path, monkeypatch):
    # índice de antes desta mudança: o metadado não tem `data_revogacao`
    antigo = _doc("RESOLUCAO_CFC_1203_2009.pdf", RES_1203)
    del antigo.metadata["data_revogacao"]
    store = PersistentDocStore(str(tmp_path / "pais"))
    store.mset([("a", antigo)])
    monkeypatch.setattr(vigencia_acervo, "_docstore", lambda: store)
    monkeypatch.setattr(vigencia_acervo, "_registro", REGISTRO_REAL)
    monkeypatch.setitem(vigencia_acervo._cache, "carimbo", None)
    assert vigencia_acervo._registro()["RESOLUCAO_CFC_1203_2009.pdf"].meta["data_revogacao"] == "2020-03-15"


def test_registro_acompanha_o_docstore(acervo, tmp_path):
    assert len(vigencia_acervo._registro()) == 3
    vigencia_acervo._docstore().mdelete(["pai1"])
    assert "RESOLUCAO_CFC_1599_2020.pdf" not in vigencia_acervo._registro()


def test_norma_antiga_e_vigente_ou_revogada_conforme_a_data_e_a_sucessora_entra_no_calculo(acervo):
    antiga = acervo["RESOLUCAO_CFC_1203_2009.pdf"]
    ctx = vigencia_acervo.avaliar_documentos([antiga], ref("2021-05-01"))
    item = ctx.itens[0]
    assert item.situacao == REVOGADO and item.sucessora == "RESOLUCAO_CFC_1599_2020.pdf"
    # a fronteira é o início de vigência da sucessora (1º/04), não a publicação (15/03)
    assert "a partir de 01/04/2020" in item.motivo
    assert vigencia_acervo.avaliar_documentos([antiga], ref("2020-03-20")).itens[0].situacao == VIGENTE
    assert vigencia_acervo.avaliar_documentos([antiga], ref("2015-01-01")).itens[0].situacao == VIGENTE


def test_sucessora_fora_do_recorte_da_auditoria_nao_conta(acervo):
    antiga = acervo["RESOLUCAO_CFC_1203_2009.pdf"]
    item = vigencia_acervo.avaliar_documentos([antiga], ref("2021-05-01"), escopo={"RESOLUCAO_CFC_1203_2009.pdf"}).itens[0]
    assert item.sucessora is None and item.situacao == REVOGADO
    # sem a sucessora, a fronteira é a data que o próprio documento declara
    assert "15/03/2020" in item.motivo and "não consta no acervo" in vigencia.descrever(item, ref("2021-05-01"))


def test_norma_nova_conhece_a_antecessora_e_nao_vigora_antes_de_abril(acervo):
    nova = acervo["RESOLUCAO_CFC_1599_2020.pdf"]
    item = vigencia_acervo.avaliar_documentos([nova], ref("2020-03-20")).itens[0]
    assert item.situacao == AINDA_NAO_VIGENTE and item.antecessora == "RESOLUCAO_CFC_1203_2009.pdf"


def test_uma_entrada_por_arquivo_mesmo_com_varios_pais(acervo):
    antiga = acervo["RESOLUCAO_CFC_1203_2009.pdf"]
    outro_pai = Document(page_content="Art. 9º Texto adicional.", metadata=dict(antiga.metadata))
    ctx = vigencia_acervo.avaliar_documentos([antiga, outro_pai], ref("2021-05-01"))
    assert [i.arquivo for i in ctx.itens] == ["RESOLUCAO_CFC_1203_2009.pdf"]


def test_trecho_da_revogacao_vem_do_texto_entregue_ao_modelo(acervo):
    ctx = vigencia_acervo.avaliar_documentos([acervo["RESOLUCAO_CFC_1203_2009.pdf"]], ref("2021-05-01"))
    assert ctx.itens[0].trecho.startswith("Revogada pela Resolução CFC nº 1.599/2020")


# ---------------------------------------------------------------- seleção da versão


def _busca_que_devolve(docs_por_arquivo):
    chamadas = []

    def buscar(query, filter_query=None, escopo=None, **_):
        chamadas.append(set(escopo))
        (alvo,) = escopo
        return Recuperacao(docs=list(docs_por_arquivo.get(alvo, [])), escopo=sorted(escopo))

    buscar.chamadas = chamadas
    return buscar


def test_versao_em_vigor_entra_na_frente_da_revogada(acervo):
    antiga, nova = acervo["RESOLUCAO_CFC_1203_2009.pdf"], acervo["RESOLUCAO_CFC_1599_2020.pdf"]
    buscar = _busca_que_devolve({"RESOLUCAO_CFC_1599_2020.pdf": [nova]})
    rec = Recuperacao(docs=[antiga])
    rec = vigencia_acervo.aplicar_versao_vigente(rec, ref("2021-05-01"), None, buscar, "objetivos", "Quais os objetivos?")
    assert [d.metadata["nome_arquivo"] for d in rec.docs] == ["RESOLUCAO_CFC_1599_2020.pdf", "RESOLUCAO_CFC_1203_2009.pdf"]
    assert buscar.chamadas == [{"RESOLUCAO_CFC_1599_2020.pdf"}]
    assert rec.versoes == [{"substitui": "RESOLUCAO_CFC_1203_2009.pdf", "em_vigor": "RESOLUCAO_CFC_1599_2020.pdf",
                            "motivo": "revogada", "trechos_trazidos": 1}]
    assert rec.resumo()["versoes_em_vigor"] == rec.versoes


def test_versao_nao_e_trocada_quando_a_antiga_ainda_valia(acervo):
    buscar = _busca_que_devolve({})
    rec = vigencia_acervo.aplicar_versao_vigente(
        Recuperacao(docs=[acervo["RESOLUCAO_CFC_1203_2009.pdf"]]), ref("2015-01-01"), None, buscar, "q", "q")
    assert buscar.chamadas == [] and rec.versoes == []
    assert "versoes_em_vigor" not in rec.resumo()


def test_versao_nao_e_buscada_de_novo_se_ja_esta_no_contexto(acervo):
    antiga, nova = acervo["RESOLUCAO_CFC_1203_2009.pdf"], acervo["RESOLUCAO_CFC_1599_2020.pdf"]
    buscar = _busca_que_devolve({})
    rec = vigencia_acervo.aplicar_versao_vigente(Recuperacao(docs=[nova, antiga]), ref("2021-05-01"), None, buscar, "q", "q")
    assert buscar.chamadas == [] and [d.metadata["nome_arquivo"] for d in rec.docs][0] == "RESOLUCAO_CFC_1599_2020.pdf"


def test_antecessora_e_trazida_quando_a_nova_ainda_nao_vigorava(acervo):
    antiga, nova = acervo["RESOLUCAO_CFC_1203_2009.pdf"], acervo["RESOLUCAO_CFC_1599_2020.pdf"]
    buscar = _busca_que_devolve({"RESOLUCAO_CFC_1203_2009.pdf": [antiga]})
    rec = vigencia_acervo.aplicar_versao_vigente(Recuperacao(docs=[nova]), ref("2020-03-20"), None, buscar, "q", "q")
    assert [d.metadata["nome_arquivo"] for d in rec.docs] == ["RESOLUCAO_CFC_1203_2009.pdf", "RESOLUCAO_CFC_1599_2020.pdf"]
    assert rec.versoes[0]["motivo"] == "ainda_nao_vigente"


def test_sucessora_sem_trecho_pertinente_fica_registrada_com_zero(acervo):
    buscar = _busca_que_devolve({})
    rec = vigencia_acervo.aplicar_versao_vigente(
        Recuperacao(docs=[acervo["RESOLUCAO_CFC_1203_2009.pdf"]]), ref("2021-05-01"), None, buscar, "q", "q")
    assert rec.versoes[0]["trechos_trazidos"] == 0


def test_falha_na_troca_de_versao_nao_derruba_a_busca_e_fica_registrada(acervo):
    def buscar(*_a, **_k):
        raise RuntimeError("chroma fora do ar")

    antiga = acervo["RESOLUCAO_CFC_1203_2009.pdf"]
    rec = vigencia_acervo.aplicar_versao_vigente(Recuperacao(docs=[antiga]), ref("2021-05-01"), None, buscar, "q", "q")
    assert rec.docs == [antiga]
    assert any("versão em vigor indisponível" in d and "chroma fora do ar" in d for d in rec.degradacoes)


def test_falha_na_verificacao_diz_que_a_vigencia_nao_foi_conferida(monkeypatch):
    monkeypatch.setattr(vigencia_acervo, "avaliar_documentos", MagicMock(side_effect=OSError("disco")))
    ctx = vigencia_acervo.avaliar_documentos_seguro([], ref("2021-05-01"))
    assert "disco" in ctx.erro and ctx.tem_o_que_dizer()
    parecer = verificar_parecer(ParecerModelo(parecer="x", estado="ABSTENCAO"), [], vigencia=ctx)
    assert any("Vigência NÃO conferida" in a for a in parecer.ajustes)
    assert parecer.vigencia["erro"].endswith("disco")


# ---------------------------------------------------------------- o parecer


def _contexto_da_antiga():
    return [TrechoContexto(arquivo="RESOLUCAO_CFC_1203_2009.pdf", pagina_inicial=1, pagina_final=1,
                           conteudo=_doc("RESOLUCAO_CFC_1203_2009.pdf", RES_1203).page_content)]


def _ctx(acervo_doc, iso, origem=ORIGEM_PERGUNTA):
    return vigencia_acervo.avaliar_documentos([acervo_doc], ref(iso, origem))


PERGUNTA_1203 = "Em 01/05/2021, a Resolução CFC nº 1.203/2009 estava em vigor?"


def test_norma_revogada_vira_desvio_do_sistema_com_o_trecho_conferido(acervo):
    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2021-05-01")
    parecer = verificar_parecer(ParecerModelo(parecer="Vigente.", estado="EVIDENCIA_DIRETA"), _contexto_da_antiga(),
                                pergunta=PERGUNTA_1203, vigencia=ctx)
    (d,) = parecer.desvios_materiais
    assert d.tipo == "NORMA_FORA_DE_VIGENCIA" and d.origem == "sistema"
    assert (d.arquivo, d.pagina) == ("RESOLUCAO_CFC_1203_2009.pdf", 1)
    assert d.trecho_citado.startswith("Revogada pela Resolução CFC nº 1.599/2020")
    # ninguém declarou página: achar o trecho não é "referência corrigida"
    assert d.verificacao.situacao == "conferido" and d.verificacao.pagina_declarada is None
    assert "RESOLUCAO_CFC_1599_2020.pdf" in d.descricao
    assert parecer.vigencia["origem"] == ORIGEM_PERGUNTA and parecer.vigencia["itens"][0]["situacao"] == REVOGADO


def test_desvio_de_vigencia_ganha_as_coordenadas_do_trecho(acervo, tmp_path, monkeypatch):
    from data_processing import coord_store
    from data_processing.ocr_pipeline import PalavraPosicionada

    monkeypatch.setattr(settings, "COORD_STORE_DIR", str(tmp_path / "coords"))
    palavras = "Revogada pela Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020.".split()

    class Pag:
        numero, origem, largura, altura = 1, "nativo", 600, 800
        palavras = []

    pag = Pag()
    pag.palavras = [PalavraPosicionada(t, 0.1 + 0.05 * i, 0.30, 0.14 + 0.05 * i, 0.32) for i, t in enumerate(palavras)]
    coord_store.salvar_coordenadas("RESOLUCAO_CFC_1203_2009.pdf", [pag])
    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2021-05-01")
    parecer = verificar_parecer(ParecerModelo(parecer="x", estado="EVIDENCIA_DIRETA"), _contexto_da_antiga(),
                                pergunta=PERGUNTA_1203, vigencia=ctx)
    assert parecer.desvios_materiais[0].verificacao.coordenadas  # o leitor de PDF destaca a linha


def test_markdown_rotula_o_desvio_de_vigencia_e_poe_a_ressalva_sob_a_conclusao(acervo):
    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2021-05-01")
    md = renderizar_markdown(verificar_parecer(ParecerModelo(parecer="x", estado="EVIDENCIA_DIRETA"),
                                               _contexto_da_antiga(), pergunta=PERGUNTA_1203, vigencia=ctx))
    assert "**Norma fora de vigência:**" in md and "trecho conferido no documento" in md
    assert "Vigência conferida na data de referência 01/05/2021, informada na pergunta" in md
    # a ressalva fica na "Verificação automática", logo abaixo da conclusão, e não só nos Desvios
    antes_dos_desvios = md.split("## Desvios Materiais")[0]
    assert 'o parecer trata de "RESOLUCAO_CFC_1203_2009.pdf", que não estava em vigor' in antes_dos_desvios


def test_documento_que_entrou_no_contexto_por_acaso_nao_ganha_desvio(acervo):
    """A validação ao vivo (G): pergunta sobre a Res. 9.999/2099 recuperou a 1.203, e o parecer, que se absteve, ganhou um desvio sobre ela."""
    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2021-05-01")
    p = verificar_parecer(ParecerModelo(parecer="Não consta.", estado="ABSTENCAO"), _contexto_da_antiga(),
                          pergunta="O que a Resolução CFC nº 9.999/2099 determina sobre o rodízio?", vigencia=ctx)
    assert [d for d in p.desvios_materiais if d.tipo == "NORMA_FORA_DE_VIGENCIA"] == []
    assert not any("Vigência" in a for a in p.ajustes)
    # mas o dossiê guarda que ela foi conferida, e que o parecer não tratou dela
    (i,) = p.vigencia["itens"]
    assert i["situacao"] == REVOGADO and i["em_foco"] is False


def test_pergunta_sobre_a_norma_vale_mesmo_que_o_modelo_se_abstenha(acervo):
    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2021-05-01")
    p = verificar_parecer(ParecerModelo(parecer="Não sei.", estado="ABSTENCAO"), _contexto_da_antiga(),
                          pergunta=PERGUNTA_1203, vigencia=ctx)
    assert [d.tipo for d in p.desvios_materiais] == ["NORMA_FORA_DE_VIGENCIA"]


def _com_desvio_do_modelo(descricao: str, arquivo: str = "RESOLUCAO_CFC_1203_2009.pdf",
                          trecho: str = "Revogada pela Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020."):
    return ParecerModelo(parecer="Revogada.", estado="EVIDENCIA_DIRETA", desvios_materiais=[
        DesvioModelo(tipo="NAO_CONFORMIDADE", descricao=descricao, arquivo=arquivo, pagina=1, trecho_citado=trecho)])


def test_desvio_do_modelo_sobre_a_mesma_vigencia_e_substituido_pelo_do_sistema(acervo):
    """A validação ao vivo (C): o modelo repetiu o achado que o prompt mandou não repetir."""
    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2021-05-01")
    modelo = _com_desvio_do_modelo("A Resolução CFC nº 1.203/2009 não estava em vigor, pois foi revogada pela 1.599/2020.")
    p = verificar_parecer(modelo, _contexto_da_antiga(), pergunta=PERGUNTA_1203, vigencia=ctx)
    assert [(d.tipo, d.origem) for d in p.desvios_materiais] == [("NORMA_FORA_DE_VIGENCIA", "sistema")]
    assert any("coincide com o achado do sistema e foi substituído por ele" in a for a in p.ajustes)


def test_outro_desvio_do_modelo_sobre_o_mesmo_arquivo_fica(acervo):
    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2021-05-01")
    p = verificar_parecer(_com_desvio_do_modelo("O art. 3º não prevê sanção para o descumprimento."),
                          _contexto_da_antiga(), pergunta=PERGUNTA_1203, vigencia=ctx)
    assert sorted(d.tipo for d in p.desvios_materiais) == ["NAO_CONFORMIDADE", "NORMA_FORA_DE_VIGENCIA"]
    assert not any("foi substituído por ele" in a for a in p.ajustes)


def test_desvio_do_modelo_sobre_a_revogacao_de_outro_arquivo_fica(acervo):
    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2021-05-01")
    # sem trecho: com o trecho "Revogada pela…" o sistema corrigiria o arquivo para onde ele de fato está (a 1.203)
    p = verificar_parecer(_com_desvio_do_modelo("O edital foi revogado.", arquivo="EDITAL_PREGAO_12_2024.pdf", trecho=""),
                          _contexto_da_antiga(), pergunta=PERGUNTA_1203, vigencia=ctx)
    assert sorted(d.tipo for d in p.desvios_materiais) == ["NAO_CONFORMIDADE", "NORMA_FORA_DE_VIGENCIA"]


def test_documento_citado_pelo_parecer_esta_em_foco_mesmo_sem_a_norma_na_pergunta(acervo):
    from ai_engine.parecer import ItemBaseModelo

    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2021-05-01")
    modelo = ParecerModelo(parecer="Exige ceticismo.", estado="EVIDENCIA_DIRETA", base_normativa=[
        ItemBaseModelo(arquivo="RESOLUCAO_CFC_1203_2009.pdf", pagina=1,
                       trecho_citado="Fica aprovada a NBC TA 200", fundamento="objeto")])
    p = verificar_parecer(modelo, _contexto_da_antiga(), pergunta="O que se exige sobre ceticismo?", vigencia=ctx)
    assert [d.tipo for d in p.desvios_materiais] == ["NORMA_FORA_DE_VIGENCIA"]


def test_norma_vigente_na_data_nao_gera_nada(acervo):
    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2015-06-01")
    parecer = verificar_parecer(ParecerModelo(parecer="x", estado="ABSTENCAO"), _contexto_da_antiga(), vigencia=ctx)
    assert parecer.desvios_materiais == [] and parecer.ajustes == []
    assert parecer.vigencia["itens"][0]["situacao"] == VIGENTE  # fica no dossiê que foi conferida


def test_contrato_vencido_sem_data_informada_e_so_aviso(acervo):
    from ai_engine.parecer import ItemBaseModelo

    contrato = acervo["CONTRATO_045_2024.pdf"]
    contexto = [TrechoContexto(arquivo="CONTRATO_045_2024.pdf", conteudo=contrato.page_content)]
    # o contrato do corpus só tem o fim de vigência; com início conhecido ele é "encerrado"
    contrato.metadata["vigencia_inicio"] = "2024-01-10"
    # o contrato não tem identidade normativa: o parecer tem de citá-lo para ele entrar em foco
    modelo = ParecerModelo(parecer="Até 31/12/2025.", estado="EVIDENCIA_DIRETA", base_normativa=[
        ItemBaseModelo(arquivo="CONTRATO_045_2024.pdf", pagina=1, trecho_citado="O prazo de vigência até 31/12/2025",
                       fundamento="prazo")])
    hoje = vigencia_acervo.avaliar_documentos([contrato], ref("2026-11-17", ORIGEM_HOJE))
    p = verificar_parecer(modelo, contexto, vigencia=hoje)
    assert p.desvios_materiais == []
    assert any(a.startswith("Vigência encerrada") and "31/12/2025" in a for a in p.ajustes)
    # com a data da transação dita, o mesmo achado é desvio
    dada = vigencia_acervo.avaliar_documentos([contrato], ref("2026-03-01", ORIGEM_PERGUNTA))
    p = verificar_parecer(modelo, contexto, vigencia=dada)
    (d,) = p.desvios_materiais
    assert d.tipo == "NORMA_FORA_DE_VIGENCIA" and "encerrada em 31/12/2025" in d.descricao
    assert d.trecho_citado.startswith("O prazo de vigência até 31/12/2025")


def test_o_esquema_do_modelo_nao_ganha_o_tipo_novo():
    from ai_engine.parecer import SCHEMA_PARECER

    enum = SCHEMA_PARECER["properties"]["desvios_materiais"]["items"]["properties"]["tipo"]["enum"]
    assert enum == ["NAO_CONFORMIDADE", "LACUNA", "CITACAO_INEXISTENTE"]
    # e o que o modelo disser com o nome do tipo do sistema não passa
    p = verificar_parecer(
        ParecerModelo(parecer="x", estado="ABSTENCAO",
                      desvios_materiais=[DesvioModelo(tipo="NORMA_FORA_DE_VIGENCIA", descricao="inventado")]), [])
    assert p.desvios_materiais[0].tipo == "LACUNA"


# ---------------------------------------------------------------- o prompt


def test_alerta_de_vigencia_entra_no_prompt_so_quando_ha_o_que_dizer(acervo):
    antiga = acervo["RESOLUCAO_CFC_1203_2009.pdf"]
    bloco = bloco_alerta_vigencia(_ctx(antiga, "2021-05-01"))
    assert "ALERTA DE VIGÊNCIA" in bloco and "revogado por Resolução CFC nº 1.599/2020" in bloco
    assert "não o repita" in bloco
    assert bloco_alerta_vigencia(_ctx(antiga, "2015-06-01")) == ""
    assert bloco_alerta_vigencia(None) == ""


def test_prazo_vencido_sem_data_informada_nao_entra_no_prompt(acervo):
    """Contrato vencido em toda pergunta sobre o contrato mudaria as respostas do gabarito sem relação com a pergunta."""
    contrato = acervo["CONTRATO_045_2024.pdf"]
    assert bloco_alerta_vigencia(vigencia_acervo.avaliar_documentos([contrato], ref("2026-11-17", ORIGEM_HOJE))) == ""
    # com a data da transação dita, entra
    assert "vigência encerrada em 31/12/2025" in bloco_alerta_vigencia(
        vigencia_acervo.avaliar_documentos([contrato], ref("2026-03-01", ORIGEM_PERGUNTA)))


def test_aviso_de_vigencia_fica_colado_ao_documento_no_contexto(acervo):
    from api.routes import montar_prompt_sintese

    antiga, contrato = acervo["RESOLUCAO_CFC_1203_2009.pdf"], acervo["CONTRATO_045_2024.pdf"]
    prompt = montar_prompt_sintese("SEMANTIC", "Em 01/05/2021, a Resolução 1.203/2009 valia?", [], [antiga, contrato],
                                   ref=ref("2021-05-01"))
    contexto = prompt.system_content.split("CONTEXTO — DOCUMENTOS RECUPERADOS")[1]
    bloco_antiga = contexto.split("[Arquivo: CONTRATO_045_2024.pdf")[0]
    assert "[Arquivo: RESOLUCAO_CFC_1203_2009.pdf" in bloco_antiga
    assert "AVISO DO SISTEMA (vigência em 01/05/2021): revogado por Resolução CFC nº 1.599/2020" in bloco_antiga
    # o contrato (indeterminado antes de 31/12/2025) não recebe aviso
    assert "AVISO DO SISTEMA" not in contexto.split("[Arquivo: CONTRATO_045_2024.pdf")[1]
    # e o parecer recebe a vigência dos documentos que ENTRARAM no contexto
    assert [i.arquivo for i in prompt.vigencia.itens] == ["RESOLUCAO_CFC_1203_2009.pdf", "CONTRATO_045_2024.pdf"]


def test_sem_nada_a_dizer_o_prompt_fica_como_era(acervo):
    from api.routes import montar_prompt_sintese

    prompt = montar_prompt_sintese("SEMANTIC", "Em 10/05/2015, a Resolução 1.203/2009 valia?", [],
                                   [acervo["RESOLUCAO_CFC_1203_2009.pdf"]], ref=ref("2015-05-10"))
    assert "ALERTA DE VIGÊNCIA" not in prompt.system_content and "AVISO DO SISTEMA" not in prompt.system_content


def test_alerta_diz_qual_versao_foi_trazida(acervo):
    ctx = vigencia_acervo.avaliar_documentos(
        [acervo["RESOLUCAO_CFC_1203_2009.pdf"]], ref("2021-05-01"),
        versoes=[{"substitui": "RESOLUCAO_CFC_1203_2009.pdf", "em_vigor": "RESOLUCAO_CFC_1599_2020.pdf",
                  "motivo": "revogada", "trechos_trazidos": 2}])
    assert 'foi trazida ao contexto no lugar de "RESOLUCAO_CFC_1203_2009.pdf"' in bloco_alerta_vigencia(ctx)


def test_vigencia_serializa_e_volta_igual(acervo):
    ctx = _ctx(acervo["RESOLUCAO_CFC_1203_2009.pdf"], "2021-05-01")
    volta = ContextoVigencia.de_dict(json.loads(json.dumps(ctx.como_dict())))
    assert volta.como_dict() == ctx.como_dict()
    assert ContextoVigencia.de_dict(None) is None and ContextoVigencia.de_dict({}) is None


# ---------------------------------------------------------------- a rota e a reexecução


ANTIGA = "RESOLUCAO_CFC_1203_2009.pdf"
TEXTO_ANTIGO = (
    f"--- [Documento: {ANTIGA} | Página: 1] ---\n"
    "RESOLUÇÃO CFC Nº 1.203/2009\n"
    "Aprova a NBC TA 200. Revogada pela Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020.\n"
    "Art. 1º Fica aprovada a NBC TA 200."
)


def _doc_revogado():
    return MagicMock(page_content=TEXTO_ANTIGO, metadata={
        "nome_arquivo": ANTIGA, "pagina": 1, "pagina_inicial": 1, "pagina_final": 1,
        "status_vigencia": "revogado", "revogado_por": "Resolução CFC nº 1.599/2020",
        "vigencia_inicio": "2010-01-01", "data_revogacao": "2020-03-15", "tipo_documento": "resolucao",
    })


def _llm(json_saida):
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.return_value = MagicMock(destination="SEMANTIC", reasoning="texto")
    llm.invoke.return_value = MagicMock(content=json_saida, response_metadata={})
    llm.stream.return_value = iter([MagicMock(content=json_saida, response_metadata={"done_reason": "stop"})])
    return llm


def _consultar(pergunta, **extra):
    llm = _llm(parecer_json("A norma está em vigor.", base=[(ANTIGA, 1, "Fica aprovada a NBC TA 200", "objeto")]))
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.get_condensed_question", return_value="NBC TA 200"), \
         patch("api.routes.recuperar_documentos", return_value=recuperacao(_doc_revogado())):
        dados = TestClient(app).post("/api/chat", json={"question": pergunta, "documentos": [ANTIGA], **extra}).json()
    return dados, llm


def test_rota_registra_o_desvio_mesmo_com_o_modelo_afirmando_que_esta_em_vigor():
    dados, llm = _consultar("Em 10/05/2021, a Resolução CFC nº 1.203/2009 estava em vigor?")
    # o modelo disse "em vigor"; o código, que leu o metadado e a data da pergunta, discorda
    tipos = [d["tipo"] for d in dados["parecer"]["desvios_materiais"]]
    assert "NORMA_FORA_DE_VIGENCIA" in tipos
    assert "**Norma fora de vigência:**" in dados["answer"]
    assert dados["parecer"]["vigencia"]["origem"] == ORIGEM_PERGUNTA
    assert dados["parecer"]["vigencia"]["data_referencia"] == "2021-05-10"
    # o prompt entregue ao modelo levou o alerta, e o dossiê guardou esse prompt
    system = llm.invoke.call_args.args[0][0].content
    assert "ALERTA DE VIGÊNCIA" in system
    assert "ALERTA DE VIGÊNCIA" in obter_dossie(dados["query_id"]).system_prompt


def test_rota_usa_o_parametro_data_referencia_do_cliente():
    dados, _ = _consultar("A Resolução CFC nº 1.203/2009 aplica-se?", data_referencia="2015-06-01")
    assert dados["parecer"]["vigencia"]["origem"] == ORIGEM_PARAMETRO
    # em 2015 a norma estava em vigor: nada a apontar
    assert [d for d in dados["parecer"]["desvios_materiais"] if d["tipo"] == "NORMA_FORA_DE_VIGENCIA"] == []
    assert dados["parecer"]["vigencia"]["itens"][0]["situacao"] == VIGENTE


def test_rota_sem_data_vale_hoje_e_norma_revogada_continua_desvio():
    dados, _ = _consultar("A Resolução CFC nº 1.203/2009 ainda está em vigor?")
    assert dados["parecer"]["vigencia"]["origem"] == ORIGEM_HOJE
    (d,) = [d for d in dados["parecer"]["desvios_materiais"] if d["tipo"] == "NORMA_FORA_DE_VIGENCIA"]
    assert "Nenhuma data de transação foi informada" in d["descricao"]


def test_rota_stream_tambem_aplica_a_vigencia():
    llm = _llm(parecer_json("Em vigor.", base=[(ANTIGA, 1, "Fica aprovada a NBC TA 200", "objeto")]))
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.get_condensed_question", return_value="q"), \
         patch("api.routes.recuperar_documentos", return_value=recuperacao(_doc_revogado())):
        res = TestClient(app).post("/api/chat/stream", json={"question": "Em 10/05/2021 valia?", "documentos": [ANTIGA]})
    final = [json.loads(l[6:]) for l in res.text.split("\n\n") if l.startswith("data: ")][-1]
    assert final["type"] == "done"
    assert any(d["tipo"] == "NORMA_FORA_DE_VIGENCIA" for d in final["parecer"]["desvios_materiais"])


def test_reexecucao_mesmo_contexto_reproduz_o_parecer_com_a_vigencia_gravada():
    dados, llm = _consultar("Em 10/05/2021 a Resolução CFC nº 1.203/2009 valia?")
    rel = reexecutar_consulta(dados["query_id"], modo="mesmo_contexto", llm=llm)
    assert rel.respostas_identicas and rel.status_determinismo == "determinismo_estrito"
    assert "Norma fora de vigência" in rel.resposta_reexecutada


def test_reexecucao_acervo_atual_usa_a_data_de_referencia_original_e_nao_a_de_hoje(monkeypatch):
    class DiaFixo(date):
        @classmethod
        def today(cls):
            return cls(2026, 11, 17)

    monkeypatch.setattr(vigencia, "date", DiaFixo)
    dados, llm = _consultar("A Resolução CFC nº 1.203/2009 ainda está em vigor?")
    assert dados["parecer"]["vigencia"]["data_referencia"] == "2026-11-17"
    monkeypatch.setattr(vigencia, "date", date)  # a reexecução acontece "meses depois": hoje já é outro dia
    with patch("data_processing.vector_ops.recuperar_documentos", return_value=recuperacao(_doc_revogado())):
        rel = reexecutar_consulta(dados["query_id"], modo="acervo_atual", llm=llm)
    assert rel.prompt_identico is True and rel.respostas_identicas


def test_dossie_sem_vigencia_gravada_reexecuta_no_dia_em_que_foi_feito():
    """Dossiê de antes da verificação: "hoje" é o dia da consulta, não o da reexecução."""
    from data_processing.reproducibility import (
        DossieConsulta, ParametrosExecucao, _dia_da_consulta, salvar_dossie,
    )

    dossie = DossieConsulta(
        pergunta_original="A Resolução CFC nº 1.203/2009 ainda está em vigor?", destination="SEMANTIC",
        reasoning_roteamento="texto", timestamp_iso="2024-05-10T15:00:00+00:00",
        parametros=ParametrosExecucao(llm_model="m", embedding_model="e", num_ctx=1, num_predict=1,
                                      system_prompt_sha256="x", formato_saida=None),
        system_prompt="prompt", resposta="r", escopo=[ANTIGA],
        parecer_estruturado={"estado": "ABSTENCAO", "referencias_nao_evidenciadas": []},
    )
    assert _dia_da_consulta(dossie) == date(2024, 5, 10)
    qid = salvar_dossie(dossie)
    llm = _llm(parecer_json("Em vigor.", base=[(ANTIGA, 1, "Fica aprovada a NBC TA 200", "objeto")]))
    with patch("data_processing.vector_ops.recuperar_documentos", return_value=recuperacao(_doc_revogado())):
        rel = reexecutar_consulta(qid, modo="acervo_atual", llm=llm)
    assert "10/05/2024, hoje" in rel.resposta_reexecutada
    assert _dia_da_consulta(SimpleNamespace(timestamp_iso="lixo")) == date.today()
