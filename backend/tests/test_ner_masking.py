"""
Testes da pseudo-anonimização LGPD determinística (GOV-4, Fase 5 — Etapa 7).

Cobre:
- CPF formatado e sem pontuação ancorado (mesmo pseudônimo para o mesmo número);
- RG ancorado, e-mail, telefone brasileiro com DDD;
- nomes de pessoas físicas em contexto de dado pessoal + propagação entre páginas;
- preservação integral de empresas (PJ), órgãos públicos, normas, valores e
  do corpus inteiro de validação (0 falsos positivos);
- mascaramento nas coordenadas (`coords_store`) mantendo o destaque visual
  alinhado às caixas originais;
- integração em `construir_documentos_pai` (metadados escalares + elevação RBAC);
- endpoint `POST /api/governance/anonymize`.
"""

import pytest
from fastapi.testclient import TestClient

from core.config import settings
from data_processing import coord_store
from data_processing.chunker import construir_documentos_pai
from data_processing.ner_masking import (
    anonimizar_paginas,
    anonimizar_texto,
    cpf_valido,
)
from data_processing.ocr_pipeline import PaginaExtraida, PalavraPosicionada
from main import app
from tools.gerar_corpus_validacao import CORPUS


def test_cpf_formatado_e_ancorado_recebem_mesmo_pseudonimo():
    texto = (
        "O servidor portador do CPF 123.456.789-01 assinou o termo. "
        "Na folha consta CPF nº 12345678901 e também o CPF 987.654.321-00."
    )
    res = anonimizar_texto(texto)

    assert "123.456.789-01" not in res.texto
    assert "12345678901" not in res.texto
    assert "987.654.321-00" not in res.texto
    assert res.texto.count("[CPF_OCULTO_1]") == 2
    assert "[CPF_OCULTO_2]" in res.texto
    assert res.relatorio.entidades_por_tipo["CPF"] == 2
    assert res.relatorio.ocorrencias_por_tipo["CPF"] == 3


def test_rg_email_e_telefone_sao_mascarados_preservando_rotulos():
    texto = (
        "Identidade: RG nº 12.345.678-9 SSP/GO, e-mail auditor.silva@exemplo.com.br, "
        "contato (62) 99876-5432 e Tel: 62 3210-1234."
    )
    res = anonimizar_texto(texto)

    assert "12.345.678-9" not in res.texto
    assert "SSP/GO" not in res.texto
    assert "auditor.silva@exemplo.com.br" not in res.texto
    assert "99876-5432" not in res.texto
    assert "3210-1234" not in res.texto
    assert "RG nº [RG_OCULTO_1]" in res.texto
    assert "[EMAIL_OCULTO_1]" in res.texto
    assert "[TELEFONE_OCULTO_1]" in res.texto
    assert "[TELEFONE_OCULTO_2]" in res.texto


def test_pessoa_fisica_qualificada_e_propagada_sem_destruir_pessoa_juridica():
    texto = (
        "Contrato firmado com AUDITORES ASSOCIADOS LTDA e MUNICÍPIO DE CONTAGEM. "
        "Representado por Carlos Eduardo Mendes, brasileiro, casado, portador do "
        "CPF 111.222.333-44. Posteriormente, Carlos Eduardo Mendes atestou a nota fiscal. "
        "Titular: Ana Paula Souza."
    )
    res = anonimizar_texto(texto)

    assert "Carlos Eduardo Mendes" not in res.texto
    assert "Ana Paula Souza" not in res.texto
    assert res.texto.count("[PESSOA_OCULTA_1]") == 2
    assert "[PESSOA_OCULTA_2]" in res.texto
    # Pessoas jurídicas e órgãos públicos ficam intactos
    assert "AUDITORES ASSOCIADOS LTDA" in res.texto
    assert "MUNICÍPIO DE CONTAGEM" in res.texto


def test_preserva_cnpj_normas_valores_e_todo_o_corpus_de_validacao():
    texto_juridico = (
        "CNPJ 12.345.678/0001-99, Processo CNJ 0001234-56.2024.8.09.0051, "
        "Lei nº 14.133/2021, Resolução CFC nº 1.203/2009, valor R$ 248.500,00 em 31/12/2025."
    )
    res = anonimizar_texto(texto_juridico)
    assert res.texto == texto_juridico
    assert res.relatorio.total_entidades == 0

    # Todo o corpus sintético de validação (sem CPF/RG/e-mail) permanece intacto
    for nome, blocos in CORPUS.items():
        bruto = "\n\n".join(blocos)
        r = anonimizar_texto(bruto)
        assert r.texto == bruto, f"Falso positivo LGPD no corpus {nome}: {r.relatorio}"


def test_consistencia_entre_paginas_e_coordenadas_preservadas(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "COORD_STORE_DIR", str(tmp_path / "coords"))

    p1 = PaginaExtraida(
        numero=1,
        texto="Carlos Eduardo Mendes, portador do CPF 123.456.789-01, assinou.",
        origem="nativo",
        palavras=[
            PalavraPosicionada("Carlos", 0.10, 0.20, 0.18, 0.22),
            PalavraPosicionada("Eduardo", 0.19, 0.20, 0.28, 0.22),
            PalavraPosicionada("Mendes,", 0.29, 0.20, 0.37, 0.22),
            PalavraPosicionada("portador", 0.38, 0.20, 0.46, 0.22),
            PalavraPosicionada("do", 0.47, 0.20, 0.50, 0.22),
            PalavraPosicionada("CPF", 0.51, 0.20, 0.56, 0.22),
            PalavraPosicionada("123.456.789-01,", 0.57, 0.20, 0.72, 0.22),
            PalavraPosicionada("assinou.", 0.73, 0.20, 0.82, 0.22),
        ],
    )
    p2 = PaginaExtraida(
        numero=2,
        texto="Pagamento liberado para Carlos Eduardo Mendes (CPF 123.456.789-01).",
        origem="nativo",
        palavras=[
            PalavraPosicionada("Pagamento", 0.10, 0.30, 0.22, 0.32),
            PalavraPosicionada("liberado", 0.23, 0.30, 0.33, 0.32),
            PalavraPosicionada("para", 0.34, 0.30, 0.40, 0.32),
            PalavraPosicionada("Carlos", 0.41, 0.30, 0.48, 0.32),
            PalavraPosicionada("Eduardo", 0.49, 0.30, 0.57, 0.32),
            PalavraPosicionada("Mendes", 0.58, 0.30, 0.66, 0.32),
            PalavraPosicionada("(CPF", 0.67, 0.30, 0.72, 0.32),
            PalavraPosicionada("123.456.789-01).", 0.73, 0.30, 0.88, 0.32),
        ],
    )

    mascaradas, rel = anonimizar_paginas([p1, p2], ativo=True)

    # Mesmo pseudônimo nas duas páginas
    assert "[PESSOA_OCULTA_1]" in mascaradas[0].texto
    assert "[PESSOA_OCULTA_1]" in mascaradas[1].texto
    assert "[CPF_OCULTO_1]" in mascaradas[0].texto
    assert "[CPF_OCULTO_1]" in mascaradas[1].texto
    assert "123.456.789-01" not in mascaradas[0].texto and "123.456.789-01" not in mascaradas[1].texto
    assert "Carlos Eduardo Mendes" not in mascaradas[0].texto and "Carlos Eduardo Mendes" not in mascaradas[1].texto
    assert rel.total_entidades == 2

    # Coordenadas gravadas sem dado pessoal cru E ainda localizáveis pelo trecho mascarado
    coord_store.salvar_coordenadas("folha.pdf", mascaradas)
    dados_p1 = coord_store.carregar_coordenadas("folha.pdf", 1)
    textos_p1 = " ".join(w["t"] for w in dados_p1["palavras"])
    assert "123.456.789-01" not in textos_p1
    assert "Carlos" not in textos_p1
    assert "[CPF_OCULTO_1]" in textos_p1
    assert "[PESSOA_OCULTA_1]" in textos_p1

    caixas = coord_store.caixas_do_trecho("folha.pdf", 1, "[PESSOA_OCULTA_1], portador do CPF [CPF_OCULTO_1]")
    assert caixas
    assert pytest.approx(caixas[0]["x0"], abs=1e-4) == 0.10
    assert pytest.approx(caixas[-1]["x1"], abs=1e-4) == 0.72


def test_chunker_aplica_lgpd_e_eleva_classificacao_para_confidencial():
    pag = PaginaExtraida(
        numero=1,
        texto=(
            "TERMO DE PAGAMENTO DE SERVIÇO TÉCNICO. "
            "Beneficiário: Maria Clara Ribeiro, portadora do CPF 321.654.987-00, "
            "recebeu o valor de R$ 15.000,00 referente à auditoria operacional."
        ),
        origem="nativo",
    )
    docs = construir_documentos_pai([pag], "termo_pagamento.pdf")
    assert len(docs) == 1
    assert "321.654.987-00" not in docs[0].page_content
    assert "Maria Clara Ribeiro" not in docs[0].page_content
    assert "[CPF_OCULTO_1]" in docs[0].page_content
    assert "[PESSOA_OCULTA_1]" in docs[0].page_content

    meta = docs[0].metadata
    assert meta["lgpd_anonimizado"] is True
    assert meta["lgpd_entidades_mascaradas"] == 2
    assert "CPF" in meta["lgpd_tipos_mascarados"]
    assert "PESSOA" in meta["lgpd_tipos_mascarados"]
    # Presença de PII eleva automaticamente a classificação RBAC para confidencial
    assert meta["nivel_acesso"] == "confidencial"


def test_validacao_digitos_cpf():
    assert cpf_valido("52998224725") is True
    assert cpf_valido("529.982.247-25") is True
    assert cpf_valido("111.111.111-11") is False
    assert cpf_valido("123.456.789-00") is False


def test_endpoint_preview_anonimizacao():
    r = TestClient(app).post(
        "/api/governance/anonymize",
        json={"texto": "CPF 529.982.247-25 e contato teste@empresa.com.br"},
    )
    assert r.status_code == 200
    corpo = r.json()
    assert "[CPF_OCULTO_1]" in corpo["texto_anonimizado"]
    assert "[EMAIL_OCULTO_1]" in corpo["texto_anonimizado"]
    assert "529.982.247-25" not in corpo["texto_anonimizado"]
    assert corpo["relatorio"]["total_entidades"] == 2


def test_nota_lgpd_no_prompt_e_condicional():
    from ai_engine.prompts import get_semantic_system_prompt

    sem_pii = get_semantic_system_prompt("Cláusula 1: valor R$ 10.000,00.", "Qual o valor?")
    assert "NOTA DE PRIVACIDADE (LGPD)" not in sem_pii

    com_pii = get_semantic_system_prompt(
        "Contratado: [PESSOA_OCULTA_1], CPF nº [CPF_OCULTO_1].",
        "Qual o CPF?",
    )
    assert "NOTA DE PRIVACIDADE (LGPD)" in com_pii
