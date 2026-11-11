"""
Testes do pipeline de extracao de paginas.

Reescritos na Etapa 1. A versao anterior mockava `PdfReader` e fixava o
comportamento antigo -- inclusive um teste que verificava o limiar de 50
caracteres como criterio de OCR. Esse criterio e exatamente o defeito ING-1:
media volume de texto, nao legibilidade, e por isso deixava passar como "texto
nativo suficiente" uma pagina inteira de nomes de glifo. Manter aquele teste
passando significaria manter o defeito. O limiar de volume continua existindo
como um dos sinais, e segue coberto abaixo; o que mudou e que ele deixou de ser
o unico.
"""

import io
from unittest.mock import MagicMock, patch

import pytest

from core.config import settings


@pytest.fixture(autouse=True)
def sem_preprocessamento(monkeypatch):
    """
    Estes testes entregam ao pipeline imagens falsas (MagicMock) e medem o
    ROTEAMENTO nativo x OCR, não a imagem. O pré-processamento OpenCV (ING-2)
    tem testes próprios em `test_preprocessamento_ocr.py`.
    """
    for chave in ("OCR_DESKEW", "OCR_DENOISE", "OCR_BINARIZE"):
        monkeypatch.setattr(settings, chave, False)

from data_processing.ocr_pipeline import (
    avaliar_legibilidade,
    extrair_paginas,
    sanitizar_texto,
)


# --- Fixtures --------------------------------------------------------------

def make_pdfplumber_page(text: str, words=None, width=600.0, height=800.0):
    page = MagicMock()
    page.extract_text.return_value = text
    page.width = width
    page.height = height
    page.extract_words.return_value = words or []
    return page


def patch_pdfplumber(pages):
    pdf = MagicMock()
    pdf.pages = pages
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=pdf)
    ctx.__exit__ = MagicMock(return_value=False)
    return patch("data_processing.ocr_pipeline.pdfplumber.open", return_value=ctx)


def make_doctr_word(value, geometry=((0.1, 0.2), (0.3, 0.25))):
    word = MagicMock()
    word.value = value
    word.geometry = geometry
    return word


def make_doctr_result(pages_words):
    result = MagicMock()
    pages = []
    for words in pages_words:
        line = MagicMock()
        line.words = [make_doctr_word(w) for w in words]
        block = MagicMock()
        block.lines = [line]
        page = MagicMock()
        page.blocks = [block]
        pages.append(page)
    result.pages = pages
    return result


TEXTO_VALIDO = (
    "CLÁUSULA PRIMEIRA - DO OBJETO. O presente contrato tem por objeto a "
    "prestação de serviços de auditoria independente das demonstrações contábeis."
)


# --- ING-1: a decisao de OCR mede legibilidade, nao volume ------------------

def test_legibilidade_aprova_texto_juridico_normal():
    legivel, motivo = avaliar_legibilidade(TEXTO_VALIDO)
    print(f"\n  [ENTRADA] texto jurídico de {len(TEXTO_VALIDO)} chars")
    print(f"  [SAÍDA]   legível={legivel} motivo={motivo}")
    assert legivel is True
    assert motivo is None


def test_legibilidade_reprova_lixo_tipografico():
    """O caso real que motivou o ING-1: página de sumário do documento.pdf."""
    texto = "SUMÁRIO\nMINICURRÍCULO DOS PROFESSORES " + "/period.numerator" * 40

    legivel, motivo = avaliar_legibilidade(texto)
    print(f"\n  [ENTRADA] {len(texto)} chars — volume suficiente pelo critério antigo (>50)")
    print(f"  [SAÍDA]   legível={legivel} motivo={motivo}")

    assert legivel is False
    assert "glifo" in motivo


def test_legibilidade_reprova_codificacao_quebrada():
    texto = "ÿþHÿþLÿþVÿþWÿþRÿþUÿþLÿþFÿþRÿþ ÿþGÿþRÿþFÿþXÿþPÿþHÿþQÿþWÿþRÿþVÿþ ÿþGÿþHÿþ"
    legivel, motivo = avaliar_legibilidade(texto)
    print(f"\n  [ENTRADA] mojibake de {len(texto)} chars")
    print(f"  [SAÍDA]   legível={legivel} motivo={motivo}")
    assert legivel is False
    assert "vogais" in motivo


def test_legibilidade_reprova_por_volume_insuficiente():
    """O limiar de volume segue valendo como primeiro sinal."""
    legivel, motivo = avaliar_legibilidade("X" * 50)
    print(f"\n  [ENTRADA] 50 chars (borda do limiar de volume)")
    print(f"  [SAÍDA]   legível={legivel} motivo={motivo}")
    assert legivel is False
    assert "insuficiente" in motivo


def test_sanitizador_remove_nomes_de_glifo():
    sujo = "MINICURRÍCULO DOS PROFESSORES " + "/period.numerator" * 5 + " /five.numerator"
    limpo = sanitizar_texto(sujo)
    print(f"\n  [ENTRADA] {sujo[:60]!r}...")
    print(f"  [SAÍDA]   {limpo!r}")
    assert limpo == "MINICURRÍCULO DOS PROFESSORES"


# --- Roteamento nativo x OCR -----------------------------------------------

def test_pagina_legivel_usa_texto_nativo_e_nao_aciona_doctr():
    pages = [make_pdfplumber_page(TEXTO_VALIDO)]

    with patch_pdfplumber(pages), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor") as mock_predictor:

        resultado = extrair_paginas(io.BytesIO(b"%PDF-1.4"))

        print(f"\n  [ENTRADA] 1 página com texto jurídico legível")
        print(f"  [CAMINHO] docTR chamado? {'Sim' if mock_docfile.from_pdf.called else 'Não'}")
        print(f"  [SAÍDA]   {len(resultado)} página(s), origem={resultado[0].origem}")

        mock_docfile.from_pdf.assert_not_called()
        mock_predictor.assert_not_called()
        assert len(resultado) == 1
        assert resultado[0].origem == "nativo"
        assert resultado[0].numero == 1


def test_pagina_com_lixo_tipografico_e_roteada_para_ocr():
    """
    Regressao do ING-1: pagina com MUITO texto, porem ilegivel, tem de ir para
    o OCR. Pelo criterio antigo (volume) ela passaria direto.
    """
    texto_sujo = "SUMÁRIO\nMINICURRÍCULO " + "/period.numerator" * 60
    pages = [make_pdfplumber_page(texto_sujo)]

    with patch_pdfplumber(pages), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor") as mock_get:

        mock_docfile.from_pdf.return_value = [MagicMock()]
        mock_get.return_value = MagicMock(return_value=make_doctr_result([["SUMÁRIO", "56"]]))

        resultado = extrair_paginas(io.BytesIO(b"%PDF-1.4"))

        print(f"\n  [ENTRADA] 1 página com {len(texto_sujo)} chars de lixo tipográfico")
        print(f"  [CAMINHO] docTR chamado? {'Sim' if mock_docfile.from_pdf.called else 'Não'} (esperado: Sim)")
        print(f"  [SAÍDA]   origem={resultado[0].origem} texto={resultado[0].texto!r}")

        mock_docfile.from_pdf.assert_called_once()
        assert resultado[0].origem == "ocr"
        assert "/period" not in resultado[0].texto


def test_pdf_hibrido_envia_ao_doctr_somente_a_pagina_ilegivel():
    pages = [make_pdfplumber_page(TEXTO_VALIDO), make_pdfplumber_page("")]
    img1, img2 = MagicMock(), MagicMock()

    with patch_pdfplumber(pages), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor") as mock_get:

        mock_docfile.from_pdf.return_value = [img1, img2]
        predictor = MagicMock(return_value=make_doctr_result([["ESCANEADO"]]))
        mock_get.return_value = predictor

        resultado = extrair_paginas(io.BytesIO(b"%PDF-1.4"))

        print(f"\n  [ENTRADA] página 1 nativa legível, página 2 vazia")
        print(f"  [CAMINHO] docTR recebeu apenas a imagem da página 2")
        for p in resultado:
            print(f"  [SAÍDA]   página {p.numero} origem={p.origem}")

        predictor.assert_called_once_with([img2])
        assert len(resultado) == 2
        assert resultado[0].origem == "nativo"
        assert resultado[1].origem == "ocr"
        assert "ESCANEADO" in resultado[1].texto


def test_pagina_sem_texto_em_nenhum_dos_dois_caminhos_e_descartada():
    pages = [make_pdfplumber_page("   ")]

    with patch_pdfplumber(pages), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor") as mock_get:

        mock_docfile.from_pdf.return_value = [MagicMock()]
        mock_get.return_value = MagicMock(return_value=make_doctr_result([[]]))

        resultado = extrair_paginas(io.BytesIO(b"%PDF-1.4"))

        print(f"\n  [ENTRADA] 1 página em branco (nativo e OCR vazios)")
        print(f"  [SAÍDA]   {len(resultado)} página(s) — descartada corretamente")

        assert resultado == []


# --- ING-9: coordenadas ----------------------------------------------------

def test_coordenadas_nativas_sao_normalizadas_em_0_1():
    palavras = [
        {"text": "CLÁUSULA", "x0": 60.0, "x1": 180.0, "top": 80.0, "bottom": 100.0},
        {"text": "PRIMEIRA", "x0": 190.0, "x1": 300.0, "top": 80.0, "bottom": 100.0},
    ]
    pages = [make_pdfplumber_page(TEXTO_VALIDO, words=palavras, width=600.0, height=800.0)]

    with patch_pdfplumber(pages), \
         patch("data_processing.ocr_pipeline.DocumentFile"), \
         patch("data_processing.ocr_pipeline.get_ocr_predictor"):

        resultado = extrair_paginas(io.BytesIO(b"%PDF-1.4"))
        p = resultado[0]

        print(f"\n  [ENTRADA] página 600x800 pt, palavra 'CLÁUSULA' em x=60..180 y=80..100")
        print(f"  [SAÍDA]   {len(p.palavras)} palavra(s) posicionada(s)")
        for w in p.palavras:
            print(f"            {w.texto!r} -> x {w.x0:.3f}..{w.x1:.3f} | y {w.y0:.3f}..{w.y1:.3f}")

        assert len(p.palavras) == 2
        primeira = p.palavras[0]
        assert primeira.texto == "CLÁUSULA"
        assert primeira.x0 == 0.1      # 60/600
        assert primeira.x1 == 0.3      # 180/600
        assert primeira.y0 == 0.1      # 80/800
        assert primeira.y1 == 0.125    # 100/800
        assert all(0.0 <= v <= 1.0 for w in p.palavras for v in (w.x0, w.y0, w.x1, w.y1))


def test_coordenadas_de_ocr_vem_do_geometry_do_doctr():
    pages = [make_pdfplumber_page("")]

    with patch_pdfplumber(pages), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor") as mock_get:

        mock_docfile.from_pdf.return_value = [MagicMock()]
        mock_get.return_value = MagicMock(return_value=make_doctr_result([["CONTRATO"]]))

        resultado = extrair_paginas(io.BytesIO(b"%PDF-1.4"))
        palavra = resultado[0].palavras[0]

        print(f"\n  [ENTRADA] página escaneada, docTR devolve 'CONTRATO' em ((0.1,0.2),(0.3,0.25))")
        print(f"  [SAÍDA]   {palavra.texto!r} -> x {palavra.x0}..{palavra.x1} | y {palavra.y0}..{palavra.y1}")

        assert palavra.texto == "CONTRATO"
        assert (palavra.x0, palavra.y0, palavra.x1, palavra.y1) == (0.1, 0.2, 0.3, 0.25)
