import os
from langchain_classic.retrievers import ParentDocumentRetriever
from langchain_core.stores import BaseStore
from langchain_core.documents import Document
from langchain_chroma import Chroma
import json

from core.config import settings
from data_processing.chunker import get_parent_splitter, get_child_splitter
from ai_engine.llm_client import get_embeddings

os.makedirs(settings.CHROMA_PERSIST_DIR, exist_ok=True)
os.makedirs(settings.DATA_DIR, exist_ok=True)

# Store para armazenamento persistente em disco (Documento Pai)
class PersistentDocStore(BaseStore[str, Document]):
    def __init__(self, path: str):
        self.path = path
        os.makedirs(self.path, exist_ok=True)
        
    def mget(self, keys):
        docs = []
        for k in keys:
            fp = os.path.join(self.path, f"{k}.json")
            if os.path.exists(fp):
                with open(fp, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    docs.append(Document(page_content=data.get("page_content", ""), metadata=data.get("metadata", {})))
            else:
                docs.append(None)
        return docs

    def mset(self, key_value_pairs):
        for k, v in key_value_pairs:
            fp = os.path.join(self.path, f"{k}.json")
            with open(fp, "w", encoding="utf-8") as f:
                v_dict = v.dict() if hasattr(v, "dict") else {"page_content": v.page_content, "metadata": v.metadata}
                json.dump(v_dict, f, ensure_ascii=False)

    def mdelete(self, keys):
        for k in keys:
            fp = os.path.join(self.path, f"{k}.json")
            if os.path.exists(fp):
                os.remove(fp)

    def yield_keys(self, prefix=None):
        for f in os.listdir(self.path):
            if f.endswith(".json"):
                yield f[:-5]

_store = PersistentDocStore(settings.PARENT_STORE_DIR)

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
            "k": 10
        }
    )
    
    return retriever

def delete_file_from_retriever(retriever, filename: str):
    """
    Remove todos os registros (documentos filhos e pais) correspondentes 
    ao nome do arquivo informado para evitar duplicidade na indexação.
    """
    vectorstore = retriever.vectorstore
    try:
        # Busca fatias filhas filtrando por nome_arquivo nos metadados
        results = vectorstore.get(where={"nome_arquivo": filename})
        ids = results.get("ids", [])
        metadatas = results.get("metadatas", [])
        
        if ids:
            print(f"[vector_ops] Removendo {len(ids)} fatias anteriores do arquivo '{filename}'...")
            
            # Coleta os IDs únicos dos documentos pais correspondentes
            parent_ids = list(set([m.get("doc_id") for m in metadatas if m and "doc_id" in m]))
            
            # Remove fatias filhas do ChromaDB
            vectorstore.delete(ids=ids)
            
            # Remove documentos pais do persistent docstore
            if parent_ids:
                print(f"[vector_ops] Removendo {len(parent_ids)} documentos pais do store...")
                retriever.docstore.mdelete(parent_ids)
    except Exception as e:
        print(f"[vector_ops] Erro ao tentar remover registros do arquivo '{filename}': {e}")

