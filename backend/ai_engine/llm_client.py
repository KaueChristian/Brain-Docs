from langchain_ollama import ChatOllama, OllamaEmbeddings
from core.config import settings

def get_llm(temperature: float = 0.0) -> ChatOllama:
    """Instancia o modelo LLM do Ollama (Llama 3)."""
    return ChatOllama(
        base_url=settings.OLLAMA_BASE_URL,
        model=settings.OLLAMA_LLM_MODEL,
        temperature=temperature,
        num_ctx=settings.OLLAMA_NUM_CTX
    )

def get_embeddings() -> OllamaEmbeddings:
    """Instancia o modelo de Embeddings do Ollama."""
    return OllamaEmbeddings(
        base_url=settings.OLLAMA_BASE_URL,
        model=settings.OLLAMA_EMBEDDING_MODEL
    )
