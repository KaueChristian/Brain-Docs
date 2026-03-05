from langchain_text_splitters import RecursiveCharacterTextSplitter
from core.config import settings

def split_documents(docs: list) -> list:
    """
    Fatia uma lista de documentos extraídos (ex: páginas de PDF) em blocos menores (chunks).
    Utiliza as configurações centralizadas de CHUNK_SIZE e CHUNK_OVERLAP.
    """
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
        length_function=len,
    )
    
    chunks = text_splitter.split_documents(docs)
    return chunks

def build_context_string(chunks: list) -> str:
    """
    Concatena todos os chunks em uma grande string de contexto.
    (Em versões com VectorDB, isso será substituído pela busca semântica).
    """
    return "\n\n".join([chunk.page_content for chunk in chunks])
