import os
from langchain_community.document_loaders import PyPDFLoader
from core.config import settings

def load_pdf(filename: str) -> list:
    """
    Carrega um arquivo PDF do diretório de dados e extrai seu conteúdo.
    """
    file_path = os.path.join(settings.DATA_DIR, filename)
    
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Arquivo não encontrado: {file_path}")
        
    print(f"      Carregando '{file_path}'...")
    loader = PyPDFLoader(file_path)
    docs = loader.load()
    
    return docs
