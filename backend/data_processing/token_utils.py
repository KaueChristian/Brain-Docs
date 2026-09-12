"""
Contagem de tokens (CHK-1).

O chunking media tamanho com `length_function=len`, ou seja, em CARACTERES.
Com `PARENT_CHUNK_SIZE=1800` isso produzia documentos-pai de ~347 tokens --
4,3x menores que os 1.500-2.000 tokens da especificacao. Chunk pequeno demais
corta a clausula do contexto do vizinho, que e exatamente o problema que o
Parent Document Retriever existe para evitar.

Aqui a medida passa a ser em tokens reais, via BPE.

Por que cl100k_base e nao o tokenizador exato do llama3.1: o Ollama nao expoe
endpoint de tokenizacao, e baixar o tokenizador oficial do Llama 3 exigiria
conta na Hugging Face -- inaceitavel para um sistema que precisa rodar 100%
offline.

O proxy nao e suposicao, foi medido: `tools/calibrate_tokenizer.py` compara
esta contagem com o `prompt_eval_count` que o proprio Ollama reporta. Em
amostras de portugues juridico/contabil de 7 a ~1.000 caracteres, a diferenca
ficou fixa em 10 tokens (o envelope do template de chat do modelo), variando
para 9 apenas na maior amostra. Diferenca constante ao longo da faixa de
tamanhos significa envelope fixo, nao vies proporcional: o erro residual do
proxy e < 0,5%. Contar 1.800 tokens aqui equivale a 1.800 tokens reais.

O arquivo BPE fica versionado em `tokenizer_cache/` de proposito: sem ele, o
tiktoken tenta baixar da internet no primeiro uso, o que quebraria a premissa
de execucao local do projeto numa maquina sem rede.
"""

import os

_CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tokenizer_cache")
os.environ.setdefault("TIKTOKEN_CACHE_DIR", _CACHE_DIR)

import tiktoken

ENCODING_NAME = "cl100k_base"

_encoder = None


def get_encoder():
    global _encoder
    if _encoder is None:
        _encoder = tiktoken.get_encoding(ENCODING_NAME)
    return _encoder


def count_tokens(text: str) -> int:
    """Numero de tokens BPE do texto. Usado como `length_function` do splitter."""
    if not text:
        return 0
    return len(get_encoder().encode(text, disallowed_special=()))
