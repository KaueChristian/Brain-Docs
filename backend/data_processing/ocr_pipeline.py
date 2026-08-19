import io
import torch
from pypdf import PdfReader
from langchain_community.docstore.document import Document

from doctr.io import DocumentFile
from doctr.models import ocr_predictor

_predictor = None

NATIVE_TEXT_THRESHOLD = 50

def get_ocr_predictor():
    global _predictor
    if _predictor is None:
        _predictor = ocr_predictor(det_arch='db_resnet50', reco_arch='crnn_vgg16_bn', pretrained=True)
        if torch.cuda.is_available():
            print("      [OCR Pipeline] CUDA disponível! Movendo o motor docTR para a GPU.")
            _predictor.to(torch.device('cuda'))
        else:
            print("      [OCR Pipeline] CUDA não disponível. Rodando o motor docTR na CPU.")
    return _predictor

def _extract_ocr_text(page_result) -> str:
    page_text = ""
    for block in page_result.blocks:
        for line in block.lines:
            words = [word.value for word in line.words]
            page_text += " ".join(words) + "\n"
    return page_text

def extract_text_from_pdf(file_stream) -> list[Document]:
    """
    Pipeline hibrido de leitura de PDF, avaliado pagina a pagina:
    1. Para cada pagina, tenta extrair a camada de texto nativa via pypdf.
    2. Paginas com texto nativo suficiente (> 50 caracteres) usam o texto do PyPDF.
    3. Paginas sem texto suficiente (escaneadas) sao enviadas individualmente ao
       docTR (OCR com Deep Learning), sem afetar as demais paginas do mesmo PDF.
    4. Uma pagina so e descartada se estiver comprovadamente vazia tanto no
       PyPDF quanto no docTR.

    Retorna uma lista de objetos Document do LangChain, com paginas numeradas
    a partir de 1 (1-indexed) nos metadados "page" e "pagina".
    """
    file_bytes = file_stream.read()
    file_stream.seek(0)

    reader = PdfReader(io.BytesIO(file_bytes))
    num_pages = len(reader.pages)

    native_texts = []
    ocr_page_indices = []

    for i, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        native_texts.append(text)
        if len(text.strip()) <= NATIVE_TEXT_THRESHOLD:
            ocr_page_indices.append(i)

    ocr_texts = {}
    if ocr_page_indices:
        print(f"      [OCR Pipeline] {len(ocr_page_indices)} pagina(s) escaneada(s) detectada(s). Acionando docTR apenas nessas paginas...")

        all_page_images = DocumentFile.from_pdf(file_bytes)
        images_to_ocr = [all_page_images[i] for i in ocr_page_indices]

        predictor = get_ocr_predictor()
        result = predictor(images_to_ocr)

        for page_index, page_result in zip(ocr_page_indices, result.pages):
            ocr_texts[page_index] = _extract_ocr_text(page_result)

    docs = []
    for i in range(num_pages):
        if i in ocr_page_indices:
            text = ocr_texts.get(i, "")
            if not text.strip():
                # Nem PyPDF nem docTR reconheceram nada de fato: cai no texto
                # nativo cru como ultimo recurso antes de descartar a pagina.
                text = native_texts[i]
        else:
            text = native_texts[i]

        if text and text.strip():
            docs.append(Document(page_content=text, metadata={"page": i + 1, "pagina": i + 1}))

    return docs
