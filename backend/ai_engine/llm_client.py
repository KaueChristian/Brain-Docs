from typing import List

from langchain_ollama import ChatOllama, OllamaEmbeddings
from core.config import settings


def get_llm(temperature: float = 0.0) -> ChatOllama:
    """Instancia o LLM local do Ollama (`settings.OLLAMA_LLM_MODEL`, qwen2.5:7b)."""
    return ChatOllama(
        base_url=settings.OLLAMA_BASE_URL,
        model=settings.OLLAMA_LLM_MODEL,
        temperature=temperature,
        num_ctx=settings.OLLAMA_NUM_CTX,
        num_predict=settings.OLLAMA_NUM_PREDICT,
    )


class PrefixedOllamaEmbeddings(OllamaEmbeddings):
    """
    Embeddings com prefixo de tarefa (CHK-5).

    A familia nomic-embed foi treinada com um prefixo que declara para que serve
    aquele texto -- "search_document: " no que vai para o indice e
    "search_query: " no que chega como pergunta. O codigo chamava o modelo sem
    prefixo nenhum, ou seja, indexava documento e consultava pergunta no MESMO
    espaco indiferenciado, jogando fora a assimetria pergunta-vs-documento que o
    modelo aprendeu. Pergunta curta e documento longo passam a ser projetados
    onde o modelo espera que estejam.

    Aplicado so quando o modelo configurado e da familia nomic: prefixo e
    contrato do modelo, e carimba-lo num modelo que nao o espera vira ruido
    literal no inicio de todo texto.
    """

    @property
    def _usa_prefixo(self) -> bool:
        return "nomic" in (self.model or "").lower()

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if self._usa_prefixo:
            texts = [f"{settings.EMBED_PREFIX_DOCUMENT}{t}" for t in texts]
        return super().embed_documents(texts)

    def embed_query(self, text: str) -> List[float]:
        if self._usa_prefixo:
            text = f"{settings.EMBED_PREFIX_QUERY}{text}"
        return super().embed_query(text)


def get_embeddings() -> PrefixedOllamaEmbeddings:
    """Instancia o modelo de Embeddings do Ollama."""
    return PrefixedOllamaEmbeddings(
        base_url=settings.OLLAMA_BASE_URL,
        model=settings.OLLAMA_EMBEDDING_MODEL
    )
