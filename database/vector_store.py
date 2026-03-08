import os
from langchain_classic.retrievers import ParentDocumentRetriever
from langchain_core.stores import InMemoryStore
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from core.config import settings
from processing.chunker import get_parent_splitter, get_child_splitter

# Garantir que a pasta do chroma persista
os.makedirs(settings.CHROMA_PERSIST_DIR, exist_ok=True)

# Store para armazenamento em memória das relações (Documento Pai)
_store = InMemoryStore()

def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    return GoogleGenerativeAIEmbeddings(
        model=settings.EMBEDDING_MODEL,
        google_api_key=settings.GOOGLE_API_KEY
    )

def get_vector_store() -> Chroma:
    """Inicializa e retorna o VectorStore ChromaDB persistente."""
    return Chroma(
        collection_name="audit_documents",
        embedding_function=get_embeddings(),
        persist_directory=settings.CHROMA_PERSIST_DIR
    )

def get_parent_document_retriever() -> ParentDocumentRetriever:
    """
    Configura e retorna o ParentDocumentRetriever.
    Dessa forma, a indexação fatiará primeiramente usando o parent_splitter (documentos maiores)
    e depois o child_splitter. O Chroma guarda os embeddings dos filhos.
    """
    vectorstore = get_vector_store()
    
    retriever = ParentDocumentRetriever(
        vectorstore=vectorstore,
        docstore=_store,
        child_splitter=get_child_splitter(),
        parent_splitter=get_parent_splitter(),
        search_kwargs={
            # Exemplos de configuração de busca: top K documentos pais
            # Reduzido de 3 para 2 para respeitar limites de tokens de contexto do modelo LLM Free.
            "k": 2
        }
    )
    
    return retriever
