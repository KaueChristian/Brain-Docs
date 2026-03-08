import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    """
    Configurações centrais do sistema.
    Em um cenário de produção (Fase 2+), isso deve ser substituído por pydantic-settings
    para validação robusta de tipos e presença.
    """
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "models/gemini-embedding-001")
    
    GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
    
    DATA_DIR = os.getenv("DATA_DIR", "data")
    CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
    
    PARENT_CHUNK_SIZE = int(os.getenv("PARENT_CHUNK_SIZE", "1000"))
    CHILD_CHUNK_SIZE = int(os.getenv("CHILD_CHUNK_SIZE", "150"))

settings = Settings()
