import os
from langchain.retrievers import ParentDocumentRetriever
from langchain.storage import InMemoryStore
from langchain_chroma import Chroma

from core.config import settings
from data_processing.chunker import get_parent_splitter, get_child_splitter
from ai_engine.llm_client import get_embeddings

os.makedirs(settings.CHROMA_PERSIST_DIR, exist_ok=True)

# Store para armazenamento em memória das relações (Documento Pai)
_store = InMemoryStore()

def get_vector_store() -> Chroma:
    """Inicializa e retorna o VectorStore ChromaDB persistente usando Ollama Embeddings."""
    return Chroma(
        collection_name="audit_documents",
        embedding_function=get_embeddings(),
        persist_directory=settings.CHROMA_PERSIST_DIR
    )

def get_parent_document_retriever() -> ParentDocumentRetriever:
    """
    Configura e retorna o ParentDocumentRetriever.
    A indexação fatia primeiramente usando o parent_splitter (documentos maiores)
    e depois o child_splitter. O Chroma guarda os embeddings dos filhos.
    """
    vectorstore = get_vector_store()
    
    retriever = ParentDocumentRetriever(
        vectorstore=vectorstore,
        docstore=_store,
        child_splitter=get_child_splitter(),
        parent_splitter=get_parent_splitter(),
        search_kwargs={
            "k": 2
        }
    )
    
    return retriever
