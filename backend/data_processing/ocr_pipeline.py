import io
import torch
from pypdf import PdfReader
from langchain_community.docstore.document import Document

from doctr.io import DocumentFile
from doctr.models import ocr_predictor

_predictor = None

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

def extract_text_from_pdf(file_stream) -> list[Document]:
    """
    Pipeline condicional para leitura de PDFs:
    1. Tenta extrair a camada de texto nativa usando pypdf.
    2. Se não houver texto suficiente (ex: PDF escaneado), faz fallback para o docTR (OCR com Deep Learning).
    
    Retorna uma lista de objetos Document do LangChain.
    """
    file_bytes = file_stream.read()
    file_stream.seek(0)
    
    reader = PdfReader(io.BytesIO(file_bytes))
    docs = []
    
    total_text_length = 0
    for i, page in enumerate(reader.pages):
        text = page.extract_text()
        if text:
            total_text_length += len(text.strip())
            docs.append(Document(page_content=text, metadata={"page": i}))
            
    # Se a quantidade de texto nativo for muito pequena em relação ao número de páginas,
    # provavelmente é um PDF formado apenas de imagens (scans) com pouquíssimo texto (como marca d'água).
    # Vamos considerar "has_text" verdadeiro se tivermos uma média de pelo menos 50 caracteres por página.
    num_pages = len(reader.pages) or 1
    has_sufficient_text = (total_text_length / num_pages) > 50
    
    if has_sufficient_text:
        print("      [OCR Pipeline] PDF com texto nativo detectado. Usando PyPDF.")
        return [d for d in docs if d.page_content.strip()]
        
    print("      [OCR Pipeline] PDF Escaneado detectado. Iniciando motor de OCR (docTR)...")
    
    # Fallback para OCR
    docs.clear()
    
    doc = DocumentFile.from_pdf(file_bytes)
    predictor = get_ocr_predictor()
    
    result = predictor(doc)
    
    for i, page in enumerate(result.pages):
        page_text = ""
        for block in page.blocks:
            for line in block.lines:
                words = [word.value for word in line.words]
                page_text += " ".join(words) + "\n"
        
        if page_text.strip():
            docs.append(Document(page_content=page_text, metadata={"page": i}))
            
    return docs