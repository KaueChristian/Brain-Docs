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
    
    GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
    
    DATA_DIR = os.getenv("DATA_DIR", "data")
    
    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "200"))

settings = Settings()
