from langchain_text_splitters import RecursiveCharacterTextSplitter
from core.config import settings

def get_parent_splitter() -> RecursiveCharacterTextSplitter:
    """Retorna o text splitter configurado para os Documentos Pais."""
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.PARENT_CHUNK_SIZE,
        chunk_overlap=settings.PARENT_CHUNK_OVERLAP,
        length_function=len,
    )

def get_child_splitter() -> RecursiveCharacterTextSplitter:
    """Retorna o text splitter configurado para os Documentos Filhos."""
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.CHILD_CHUNK_SIZE,
        chunk_overlap=settings.CHILD_CHUNK_OVERLAP,
        length_function=len,
    )

def inject_audit_metadata(docs: list, filename: str = None) -> list:
    """
    Injeta metadados de auditoria simulados nos documentos carregados e, para
    documentos com pagina conhecida (ex: PDFs), prefixa o page_content com um
    cabeçalho estruturado para permitir busca posicional ("o que diz na pagina X").
    """
    import os
    for doc in docs:
        if not hasattr(doc, 'metadata') or doc.metadata is None:
            doc.metadata = {}

        source_path = doc.metadata.get('source', filename or 'Desconhecido')
        nome_arquivo = os.path.basename(source_path) if source_path != 'Desconhecido' else 'Desconhecido'
        pagina = doc.metadata.get('pagina', doc.metadata.get('page', 'Desconhecida'))

        # Tags simuladas para a Fase 1
        doc.metadata.update({
            "jurisdicao": "BR",
            "ano_fiscal": "2024",
            "tipo_documento": "edital",
            "nome_arquivo": nome_arquivo,
            "pagina": pagina
        })

        if pagina != 'Desconhecida':
            header = f"--- [Documento: {nome_arquivo} | Página: {pagina}] ---\n"
            if not doc.page_content.startswith(header):
                doc.page_content = header + doc.page_content
    return docs
