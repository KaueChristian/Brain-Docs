"""
Contagem de tokens (CHK-1).

O chunking media tamanho com `length_function=len`, ou seja, em CARACTERES.
Com `PARENT_CHUNK_SIZE=1800` isso produzia documentos-pai de ~347 tokens --
4,3x menores que os 1.500-2.000 tokens da especificacao. Chunk pequeno demais
corta a clausula do contexto do vizinho, que e exatamente o problema que o
Parent Document Retriever existe para evitar.

Aqui a medida passa a ser em tokens reais, via BPE.

Por que cl100k_base e nao o tokenizador exato do LLM: o Ollama nao expoe
endpoint de tokenizacao, e baixar o tokenizador oficial do modelo exigiria
conta na Hugging Face -- inaceitavel para um sistema que precisa rodar 100%
offline. Alem disso, o chunking nao pode depender do LLM da vez: trocar de
modelo nao deve obrigar a reindexar o acervo.

O proxy nao e suposicao, foi medido: `tools/calibrate_tokenizer.py` compara
esta contagem com o `prompt_eval_count` que o proprio Ollama reporta.
  - llama3.1:8b (10/09/2026): diferenca fixa em 10 tokens (o envelope do
    template de chat) de 7 a ~1.000 caracteres -- erro residual < 0,5%.
  - qwen2.5:7b (24/09/2026, modelo atual): envelope de ~29 tokens, mas o
    proxy SUBESTIMA o qwen em texto numerico (o qwen tokeniza digito a
    digito): +10 tokens sobre 54 numa frase com "R$ 1.234.567,89", ~+3% em
    texto normativo corrido. Por isso a reserva da janela subiu para 4.000
    (`CONTEXT_TOKEN_RESERVE`, ver core/config.py). O tamanho dos pais no
    splitter continua em cl100k -- e so uma unidade de medida estavel.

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
