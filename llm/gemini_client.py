from langchain_google_genai import ChatGoogleGenerativeAI
from core.config import settings

def get_gemini_llm(temperature: float = 0.0) -> ChatGoogleGenerativeAI:
    """
    Inicializa e retorna o cliente do modelo Gemini do Google.
    
    Args:
        temperature (float): Controle de criatividade. 0.0 é ideal para análise conservadora e exata (zero-alucinação).
    """
    if not settings.GOOGLE_API_KEY or settings.GOOGLE_API_KEY == "sua_chave_de_api_aqui":
        raise ValueError("Chave da API do Google não configurada (GOOGLE_API_KEY).")
        
    llm = ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        temperature=temperature,
        google_api_key=settings.GOOGLE_API_KEY
    )
    
    return llm
