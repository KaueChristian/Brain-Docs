import os
from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()

class Settings:
    """Configurações centrais do sistema focadas em Ollama Local."""
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_LLM_MODEL = os.getenv("OLLAMA_LLM_MODEL", "llama3")
    OLLAMA_EMBEDDING_MODEL = os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")

    DATA_DIR = os.getenv("DATA_DIR", "../data/raw_pdfs")
    CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "../data/chromadb_store")
    STRUCTURED_DATA_DIR = os.getenv("STRUCTURED_DATA_DIR", "../data/structured")
    PARENT_STORE_DIR = os.getenv("PARENT_STORE_DIR", "../data/parent_store")
    
    PARENT_CHUNK_SIZE = int(os.getenv("PARENT_CHUNK_SIZE", "1000"))
    CHILD_CHUNK_SIZE = int(os.getenv("CHILD_CHUNK_SIZE", "200"))

settings = Settings()

class DBSettings(BaseSettings):
    DB_HOST: str
    DB_PORT: int
    DB_USER: str
    DB_PASSWORD: str
    DB_NAME: str

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://"
            f"{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}"
            f"/{self.DB_NAME}"
        )


DB_settings = DBSettings()