import io
import pytest
from unittest.mock import patch, MagicMock
from data_processing.ocr_pipeline import extract_text_from_pdf


# --- Fixtures de paginas simuladas ---

def make_mock_reader(text_per_page: str, num_pages: int = 1):
    """Cria um PdfReader mockado com paginas contendo o texto especificado."""
    mock_page = MagicMock()
    mock_page.extract_text.return_value = text_per_page
    mock_reader = MagicMock()
    mock_reader.pages = [mock_page] * num_pages
    return mock_reader


def make_mock_doctr_result(words: list[str]):
    """Cria um resultado mockado do docTR com as palavras especificadas."""
    mock_word = MagicMock()
    mock_word.value = " ".join(words)
    mock_line = MagicMock()
    mock_line.words = [mock_word]
    mock_block = MagicMock()
    mock_block.lines = [mock_line]
    mock_page = MagicMock()
    mock_page.blocks = [mock_block]
    mock_result = MagicMock()
    mock_result.pages = [mock_page]
    return mock_result


# --- Testes do caminho nativo (PyPDF) ---

def test_ocr_usa_pypdf_quando_texto_e_suficiente():
    """PDF com texto nativo rico (>50 chars/pagina) -> PyPDF retorna docs, docTR NAO e chamado."""
    input_text = "A" * 200
    mock_reader = make_mock_reader(text_per_page=input_text)

    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor") as mock_predictor:

        result = extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))

        print(f"\n  [ENTRADA]  texto simulado: {len(input_text)} chars/pagina")
        print(f"  [CAMINHO]  PyPDF (nativo) - docTR chamado? {'Sim' if mock_docfile.from_pdf.called else 'Nao'}")
        print(f"  [SAIDA]    {len(result)} documento(s) retornado(s)")
        for i, doc in enumerate(result):
            print(f"             doc[{i}] -> {len(doc.page_content)} chars | preview: '{doc.page_content[:40]}...'")

        mock_docfile.from_pdf.assert_not_called()
        mock_predictor.assert_not_called()
        assert len(result) == 1
        assert input_text in result[0].page_content


def test_ocr_pypdf_filtra_paginas_vazias():
    """Garante que paginas sem conteudo sao removidas do resultado mesmo no caminho nativo."""
    rich_page = MagicMock()
    rich_page.extract_text.return_value = "B" * 200

    empty_page = MagicMock()
    empty_page.extract_text.return_value = "   "

    mock_reader = MagicMock()
    mock_reader.pages = [rich_page, empty_page]

    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader), \
         patch("data_processing.ocr_pipeline.DocumentFile"), \
         patch("data_processing.ocr_pipeline.get_ocr_predictor"):

        result = extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))

        print(f"\n  [ENTRADA]  2 paginas: pagina 0 com {len('B'*200)} chars, pagina 1 so com espacos")
        print(f"  [CAMINHO]  PyPDF (nativo)")
        print(f"  [SAIDA]    {len(result)} documento(s) retornado(s) (pagina vazia filtrada)")
        for i, doc in enumerate(result):
            print(f"             doc[{i}] -> {len(doc.page_content)} chars | preview: '{doc.page_content[:40]}...'")

        assert len(result) == 1
        assert "B" * 200 in result[0].page_content


# --- Testes do caminho OCR (docTR) ---

def test_ocr_aciona_doctr_quando_pdf_e_escaneado():
    """PDF sem texto nativo (escaneado) -> docTR e acionado e retorna texto do OCR."""
    mock_reader = make_mock_reader(text_per_page="")

    ocr_words = ["CONTRATO", "001/2024"]
    mock_doctr_result = make_mock_doctr_result(ocr_words)
    mock_predictor_fn = MagicMock(return_value=mock_doctr_result)
    mock_doc = MagicMock()

    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor", return_value=mock_predictor_fn):

        mock_docfile.from_pdf.return_value = mock_doc
        result = extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))

        print(f"\n  [ENTRADA]  PDF escaneado (0 chars de texto nativo)")
        print(f"  [CAMINHO]  docTR (OCR) - chamado? {'Sim' if mock_docfile.from_pdf.called else 'Nao'}")
        print(f"  [SAIDA]    {len(result)} documento(s) retornado(s)")
        for i, doc in enumerate(result):
            print(f"             doc[{i}] -> conteudo: '{doc.page_content}'")

        mock_docfile.from_pdf.assert_called_once()
        mock_predictor_fn.assert_called_once_with(mock_doc)
        assert len(result) == 1
        assert "CONTRATO" in result[0].page_content


def test_ocr_doctr_ignora_paginas_sem_texto_reconhecido():
    """Se o docTR nao reconhecer nenhuma palavra em uma pagina, ela nao deve aparecer no resultado."""
    mock_reader = make_mock_reader(text_per_page="")

    mock_line = MagicMock()
    mock_line.words = []
    mock_block = MagicMock()
    mock_block.lines = [mock_line]
    mock_page = MagicMock()
    mock_page.blocks = [mock_block]
    mock_result = MagicMock()
    mock_result.pages = [mock_page]

    mock_predictor_fn = MagicMock(return_value=mock_result)
    mock_doc = MagicMock()

    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor", return_value=mock_predictor_fn):

        mock_docfile.from_pdf.return_value = mock_doc
        result = extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))

        print(f"\n  [ENTRADA]  PDF escaneado com 1 pagina - 0 palavras detectadas pelo OCR")
        print(f"  [CAMINHO]  docTR (OCR)")
        print(f"  [SAIDA]    {len(result)} documento(s) - pagina sem texto foi descartada corretamente")

        assert len(result) == 0


def test_ocr_threshold_exato_de_50_chars_por_pagina():
    """Valida que o threshold de 50 chars/pagina e aplicado corretamente.

    - 51+ chars/pagina -> caminho nativo (PyPDF), docTR NAO e chamado.
    - 50 chars/pagina  -> ainda cai no OCR (nao satisfaz > 50).
    - 49 chars/pagina  -> cai no OCR.
    """
    print()

    # 51 caracteres -> PyPDF
    mock_reader_51 = make_mock_reader(text_per_page="X" * 51)
    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader_51), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_df, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor"):
        extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))
        print(f"  [51 chars]  docTR chamado? {'Sim' if mock_df.from_pdf.called else 'Nao'} -> esperado: Nao")
        mock_df.from_pdf.assert_not_called()

    # 50 caracteres -> OCR (borda do threshold)
    mock_reader_50 = make_mock_reader(text_per_page="X" * 50)
    mock_predictor_fn_50 = MagicMock(return_value=MagicMock(pages=[]))
    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader_50), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_df, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor", return_value=mock_predictor_fn_50):
        mock_df.from_pdf.return_value = MagicMock()
        extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))
        print(f"  [50 chars]  docTR chamado? {'Sim' if mock_df.from_pdf.called else 'Nao'} -> esperado: Sim (borda do threshold)")
        mock_df.from_pdf.assert_called_once()

    # 49 caracteres -> OCR
    mock_reader_49 = make_mock_reader(text_per_page="X" * 49)
    mock_predictor_fn_49 = MagicMock(return_value=MagicMock(pages=[]))
    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader_49), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_df, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor", return_value=mock_predictor_fn_49):
        mock_df.from_pdf.return_value = MagicMock()
        extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))
        print(f"  [49 chars]  docTR chamado? {'Sim' if mock_df.from_pdf.called else 'Nao'} -> esperado: Sim")
        mock_df.from_pdf.assert_called_once()
