from typing import List, Optional

import httpx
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


def obter_digest_modelo(modelo: str, timeout: float = 2.0) -> Optional[str]:
    """
    Digest (sha256) do modelo instalado no Ollama, ou None se não deu para ler.

    O nome `qwen2.5:7b` não prova qual peso rodou — um `ollama pull` posterior o
    troca sem mudar o nome. O digest é o que o dossiê de reprodutibilidade
    precisa para afirmar "mesmo modelo". Falha silenciosa de propósito: auditar
    não pode derrubar a resposta, e o dossiê registra a ausência como `null`.
    """
    try:
        res = httpx.get(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags", timeout=timeout)
        res.raise_for_status()
        for item in res.json().get("models", []):
            if modelo in (item.get("name"), item.get("model")):
                return item.get("digest")
    except Exception as e:
        print(f"[llm_client] Não consegui ler o digest de '{modelo}': {e}")
    return None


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
