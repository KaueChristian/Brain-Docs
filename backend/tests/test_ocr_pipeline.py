import io
import pytest
from unittest.mock import patch, MagicMock
from data_processing.ocr_pipeline import extract_text_from_pdf


# --- Fixtures de paginas simuladas ---

def make_mock_page(text: str):
    mock_page = MagicMock()
    mock_page.extract_text.return_value = text
    return mock_page


def make_mock_reader(pages_text: list[str]):
    """Cria um PdfReader mockado com uma pagina por item de pages_text."""
    mock_reader = MagicMock()
    mock_reader.pages = [make_mock_page(t) for t in pages_text]
    return mock_reader


def make_mock_doctr_page(words: list[str]):
    """Cria uma pagina de resultado docTR com as palavras especificadas."""
    mock_word_objs = [MagicMock(value=w) for w in words]
    mock_line = MagicMock()
    mock_line.words = mock_word_objs
    mock_block = MagicMock()
    mock_block.lines = [mock_line]
    mock_page = MagicMock()
    mock_page.blocks = [mock_block]
    return mock_page


def make_mock_doctr_result(pages_words: list[list[str]]):
    """Cria um resultado mockado do docTR com uma pagina por lista de palavras."""
    mock_result = MagicMock()
    mock_result.pages = [make_mock_doctr_page(words) for words in pages_words]
    return mock_result


# --- Testes do caminho nativo (PyPDF) ---

def test_ocr_usa_pypdf_quando_texto_e_suficiente():
    """PDF com texto nativo rico (>50 chars/pagina) -> PyPDF retorna docs, docTR NAO e chamado."""
    input_text = "A" * 200
    mock_reader = make_mock_reader([input_text])

    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor") as mock_predictor:

        result = extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))

        print(f"\n  [ENTRADA]  texto simulado: {len(input_text)} chars/pagina")
        print(f"  [CAMINHO]  PyPDF (nativo) - docTR chamado? {'Sim' if mock_docfile.from_pdf.called else 'Nao'}")
        print(f"  [SAIDA]    {len(result)} documento(s) retornado(s)")
        for i, doc in enumerate(result):
            print(f"             doc[{i}] -> pagina {doc.metadata['page']} | {len(doc.page_content)} chars")

        mock_docfile.from_pdf.assert_not_called()
        mock_predictor.assert_not_called()
        assert len(result) == 1
        assert input_text in result[0].page_content
        assert result[0].metadata["page"] == 1
        assert result[0].metadata["pagina"] == 1


def test_ocr_pypdf_filtra_paginas_vazias():
    """Garante que paginas sem conteudo (nativo e OCR) sao removidas do resultado."""
    mock_reader = make_mock_reader(["B" * 200, "   "])

    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor") as mock_get_predictor:

        mock_docfile.from_pdf.return_value = [MagicMock(), MagicMock()]
        mock_predictor_fn = MagicMock(return_value=make_mock_doctr_result([[]]))
        mock_get_predictor.return_value = mock_predictor_fn

        result = extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))

        print(f"\n  [ENTRADA]  2 paginas: pagina 1 com {len('B'*200)} chars, pagina 2 so com espacos")
        print(f"  [CAMINHO]  PyPDF (nativo) + docTR (fallback da pagina 2, sem palavras reconhecidas)")
        print(f"  [SAIDA]    {len(result)} documento(s) retornado(s) (pagina vazia filtrada)")
        for i, doc in enumerate(result):
            print(f"             doc[{i}] -> pagina {doc.metadata['page']} | {len(doc.page_content)} chars")

        assert len(result) == 1
        assert "B" * 200 in result[0].page_content
        assert result[0].metadata["page"] == 1


# --- Testes do caminho OCR (docTR) ---

def test_ocr_aciona_doctr_quando_pdf_e_escaneado():
    """PDF sem texto nativo (escaneado) -> docTR e acionado apenas para essa pagina."""
    mock_reader = make_mock_reader([""])

    mock_doctr_result = make_mock_doctr_result([["CONTRATO", "001/2024"]])
    mock_predictor_fn = MagicMock(return_value=mock_doctr_result)
    mock_page_image = MagicMock()

    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor", return_value=mock_predictor_fn):

        mock_docfile.from_pdf.return_value = [mock_page_image]
        result = extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))

        print(f"\n  [ENTRADA]  PDF escaneado (0 chars de texto nativo, 1 pagina)")
        print(f"  [CAMINHO]  docTR (OCR) - chamado? {'Sim' if mock_docfile.from_pdf.called else 'Nao'}")
        print(f"  [SAIDA]    {len(result)} documento(s) retornado(s)")
        for i, doc in enumerate(result):
            print(f"             doc[{i}] -> pagina {doc.metadata['page']} | conteudo: '{doc.page_content.strip()}'")

        mock_docfile.from_pdf.assert_called_once()
        mock_predictor_fn.assert_called_once_with([mock_page_image])
        assert len(result) == 1
        assert "CONTRATO" in result[0].page_content
        assert result[0].metadata["page"] == 1


def test_ocr_processa_apenas_paginas_escaneadas_em_pdf_hibrido():
    """PDF hibrido (pagina 1 nativa, pagina 2 escaneada) -> docTR e chamado somente com a imagem da pagina 2."""
    mock_reader = make_mock_reader(["C" * 200, ""])

    mock_doctr_result = make_mock_doctr_result([["ESCANEADO"]])
    mock_predictor_fn = MagicMock(return_value=mock_doctr_result)
    mock_page_image_1 = MagicMock()
    mock_page_image_2 = MagicMock()

    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor", return_value=mock_predictor_fn):

        mock_docfile.from_pdf.return_value = [mock_page_image_1, mock_page_image_2]
        result = extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))

        print(f"\n  [ENTRADA]  PDF hibrido: pagina 1 nativa (200 chars), pagina 2 escaneada (0 chars)")
        print(f"  [CAMINHO]  PyPDF (pagina 1) + docTR (pagina 2 apenas)")
        print(f"  [SAIDA]    {len(result)} documento(s) retornado(s)")
        for i, doc in enumerate(result):
            print(f"             doc[{i}] -> pagina {doc.metadata['page']} | preview: '{doc.page_content.strip()[:30]}'")

        # docTR deve receber APENAS a imagem da pagina escaneada (indice 1), nao a pagina nativa.
        mock_predictor_fn.assert_called_once_with([mock_page_image_2])
        assert len(result) == 2
        assert result[0].metadata["page"] == 1
        assert "C" * 200 in result[0].page_content
        assert result[1].metadata["page"] == 2
        assert "ESCANEADO" in result[1].page_content


def test_ocr_doctr_ignora_paginas_sem_texto_reconhecido():
    """Se o docTR nao reconhecer nenhuma palavra em uma pagina (e o PyPDF tambem nao), ela nao deve aparecer no resultado."""
    mock_reader = make_mock_reader([""])
    mock_doctr_result = make_mock_doctr_result([[]])
    mock_predictor_fn = MagicMock(return_value=mock_doctr_result)
    mock_page_image = MagicMock()

    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_docfile, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor", return_value=mock_predictor_fn):

        mock_docfile.from_pdf.return_value = [mock_page_image]
        result = extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))

        print(f"\n  [ENTRADA]  PDF escaneado com 1 pagina - 0 palavras detectadas pelo OCR")
        print(f"  [CAMINHO]  docTR (OCR)")
        print(f"  [SAIDA]    {len(result)} documento(s) - pagina sem texto foi descartada corretamente")

        assert len(result) == 0


def test_ocr_threshold_exato_de_50_chars_por_pagina():
    """Valida que o threshold de 50 chars/pagina e aplicado por pagina.

    - 51+ chars/pagina -> caminho nativo (PyPDF), docTR NAO e chamado.
    - 50 chars/pagina  -> ainda cai no OCR (nao satisfaz > 50).
    - 49 chars/pagina  -> cai no OCR.
    """
    print()

    # 51 caracteres -> PyPDF
    mock_reader_51 = make_mock_reader(["X" * 51])
    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader_51), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_df, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor"):
        extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))
        print(f"  [51 chars]  docTR chamado? {'Sim' if mock_df.from_pdf.called else 'Nao'} -> esperado: Nao")
        mock_df.from_pdf.assert_not_called()

    # 50 caracteres -> OCR (borda do threshold)
    mock_reader_50 = make_mock_reader(["X" * 50])
    mock_predictor_fn_50 = MagicMock(return_value=make_mock_doctr_result([[]]))
    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader_50), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_df, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor", return_value=mock_predictor_fn_50):
        mock_df.from_pdf.return_value = [MagicMock()]
        extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))
        print(f"  [50 chars]  docTR chamado? {'Sim' if mock_df.from_pdf.called else 'Nao'} -> esperado: Sim (borda do threshold)")
        mock_df.from_pdf.assert_called_once()

    # 49 caracteres -> OCR
    mock_reader_49 = make_mock_reader(["X" * 49])
    mock_predictor_fn_49 = MagicMock(return_value=make_mock_doctr_result([[]]))
    with patch("data_processing.ocr_pipeline.PdfReader", return_value=mock_reader_49), \
         patch("data_processing.ocr_pipeline.DocumentFile") as mock_df, \
         patch("data_processing.ocr_pipeline.get_ocr_predictor", return_value=mock_predictor_fn_49):
        mock_df.from_pdf.return_value = [MagicMock()]
        extract_text_from_pdf(io.BytesIO(b"%PDF-1.4 dummy"))
        print(f"  [49 chars]  docTR chamado? {'Sim' if mock_df.from_pdf.called else 'Nao'} -> esperado: Sim")
        mock_df.from_pdf.assert_called_once()
