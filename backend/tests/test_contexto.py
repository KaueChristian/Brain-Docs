"""
Testes do bloco de contexto entregue ao LLM (`routes.montar_contexto`).

A garantia central aqui e "o que for citado foi lido". Ela nasceu de uma falha
observada em execucao real depois que o CHK-1 aumentou o documento-pai: 10
trechos somaram 14.487 tokens contra uma janela de 8.192, o Ollama truncou o
prompt em silencio, o modelo respondeu que o contrato perguntado nao existia --
e a API devolveu esse mesmo contrato na lista de fontes da resposta.
"""

from unittest.mock import patch

from api.models import SourceItem
from api.routes import montar_contexto
from data_processing.token_utils import count_tokens


class DocFalso:
    def __init__(self, **metadata):
        self.metadata = metadata


def trecho(n_tokens: int, marcador: str) -> str:
    """Texto de tamanho aproximado controlado, identificavel pelo marcador."""
    unidade = f"{marcador} clausula de obrigacoes contratuais previstas no instrumento. "
    texto = unidade * max(1, n_tokens // count_tokens(unidade))
    return texto


def test_cabecalho_declara_intervalo_quando_o_trecho_atravessa_paginas():
    doc = DocFalso(pagina_inicial=1, pagina_final=25)
    src = SourceItem(content="conteudo", filename="edital.pdf", page=1)

    ctx, usadas = montar_contexto([doc], [src])
    print(f"\n  [SAÍDA] {ctx.splitlines()[0]}")

    assert "Páginas: 1-25" in ctx
    assert len(usadas) == 1


def test_cabecalho_declara_pagina_unica_quando_o_trecho_nao_atravessa():
    doc = DocFalso(pagina_inicial=7, pagina_final=7)
    src = SourceItem(content="conteudo", filename="edital.pdf", page=7)

    ctx, _ = montar_contexto([doc], [src])
    print(f"\n  [SAÍDA] {ctx.splitlines()[0]}")

    assert "Página: 7" in ctx
    assert "Páginas:" not in ctx


def test_contexto_e_cortado_no_orcamento_da_janela():
    docs, srcs = [], []
    for i in range(10):
        docs.append(DocFalso(pagina_inicial=i + 1, pagina_final=i + 1))
        srcs.append(SourceItem(content=trecho(1500, f"BLOCO{i}"), filename=f"doc{i}.pdf", page=i + 1))

    with patch("api.routes.settings") as s:
        s.OLLAMA_NUM_CTX = 8192
        s.CONTEXT_TOKEN_RESERVE = 3000
        ctx, usadas = montar_contexto(docs, srcs)

    print(f"\n  [ENTRADA] 10 trechos de ~1500 tokens, orçamento = 8192-3000 = 5192")
    print(f"  [SAÍDA]   {len(usadas)} trecho(s) enviados, {count_tokens(ctx)} tokens")

    assert len(usadas) < 10
    assert count_tokens(ctx) <= 5192


def test_fontes_devolvidas_sao_exatamente_as_que_o_modelo_leu():
    """Citar fonte que nao entrou no contexto e uma citacao sem lastro."""
    docs, srcs = [], []
    for i in range(10):
        docs.append(DocFalso(pagina_inicial=i + 1, pagina_final=i + 1))
        srcs.append(SourceItem(content=trecho(1500, f"BLOCO{i}"), filename=f"doc{i}.pdf", page=i + 1))

    with patch("api.routes.settings") as s:
        s.OLLAMA_NUM_CTX = 8192
        s.CONTEXT_TOKEN_RESERVE = 3000
        ctx, usadas = montar_contexto(docs, srcs)

    descartadas = [s for s in srcs if s not in usadas]
    print(f"\n  [SAÍDA] {len(usadas)} fonte(s) devolvida(s), {len(descartadas)} descartada(s)")

    for src in usadas:
        assert src.content[:80] in ctx, f"{src.filename} foi citada mas não entrou no contexto"
    for src in descartadas:
        assert src.content[:80] not in ctx, f"{src.filename} entrou no contexto mas não foi citada"


def test_trecho_mais_relevante_nunca_e_descartado():
    """
    O corte comeca pelo fim da lista, que vem ordenada por relevancia. Mesmo um
    unico trecho maior que o orcamento e enviado: entregar contexto nenhum ao
    modelo seria pior do que entregar um trecho grande.
    """
    docs = [DocFalso(pagina_inicial=1, pagina_final=1)]
    srcs = [SourceItem(content=trecho(9000, "GIGANTE"), filename="grande.pdf", page=1)]

    with patch("api.routes.settings") as s:
        s.OLLAMA_NUM_CTX = 8192
        s.CONTEXT_TOKEN_RESERVE = 3000
        ctx, usadas = montar_contexto(docs, srcs)

    print(f"\n  [ENTRADA] 1 trecho de ~9000 tokens, orçamento 5192")
    print(f"  [SAÍDA]   {len(usadas)} trecho(s) enviados")

    assert len(usadas) == 1
    assert "GIGANTE" in ctx
