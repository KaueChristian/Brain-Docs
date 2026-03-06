from langchain_text_splitters import RecursiveCharacterTextSplitter
from core.config import settings

def get_parent_splitter() -> RecursiveCharacterTextSplitter:
    """Retorna o text splitter configurado para os Documentos Pais."""
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.PARENT_CHUNK_SIZE,
        chunk_overlap=200, # Valor fixo razoável ou poderia vir de config
        length_function=len,
    )

def get_child_splitter() -> RecursiveCharacterTextSplitter:
    """Retorna o text splitter configurado para os Documentos Filhos."""
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.CHILD_CHUNK_SIZE,
        chunk_overlap=50,
        length_function=len,
    )

def inject_audit_metadata(docs: list) -> list:
    """
    Injeta metadados de auditoria simulados nos documentos carregados.
    Na Fase 2, essa extração pode ser feita por modelos dinâmicos/OCR.
    """
    for doc in docs:
        if not hasattr(doc, 'metadata') or doc.metadata is None:
            doc.metadata = {}
        
        # Tags simuladas para a Fase 1
        doc.metadata.update({
            "jurisdicao": "BR",
            "ano_fiscal": "2024",
            "tipo_documento": "edital"
        })
    return docs
