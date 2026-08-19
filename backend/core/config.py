import os
from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()

class Settings:
    """Configurações centrais do sistema focadas em Ollama Local."""
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_LLM_MODEL = os.getenv("OLLAMA_LLM_MODEL", "llama3")
    OLLAMA_EMBEDDING_MODEL = os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")
    OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))

    DATA_DIR = os.getenv("DATA_DIR", "../data/raw_pdfs")
    CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "../data/chromadb_store")
    STRUCTURED_DATA_DIR = os.getenv("STRUCTURED_DATA_DIR", "../data/structured")
    PARENT_STORE_DIR = os.getenv("PARENT_STORE_DIR", "../data/parent_store")

    PARENT_CHUNK_SIZE = int(os.getenv("PARENT_CHUNK_SIZE", "1800"))
    PARENT_CHUNK_OVERLAP = int(os.getenv("PARENT_CHUNK_OVERLAP", "200"))
    CHILD_CHUNK_SIZE = int(os.getenv("CHILD_CHUNK_SIZE", "400"))
    CHILD_CHUNK_OVERLAP = int(os.getenv("CHILD_CHUNK_OVERLAP", "80"))

settings = Settings()

class DBSettings(BaseSettings):
    """Banco local em arquivo (SQLite) — sem servidor externo para desenvolvimento single-dev."""
    DATABASE_URL: str = "sqlite:///../data/braindocs.db"

    @property
    def database_url(self) -> str:
        return self.DATABASE_URL


DB_settings = DBSettings()