"""
Saneamento da pergunta reescrita pela LLM antes da busca (BUG-COND-2, BUG-COND-3).

As saídas "reais" abaixo foram copiadas literalmente do llama3.1:8b na
revalidação de 17/09/2026 -- são o formato que de fato chegava ao retriever.
"""

import pytest

from api.routes import _sanitize_condensed

ORIGINAL = "o que diz a pagina 45?"


@pytest.mark.parametrize("saida_llm", [
    "A pergunta de acompanhamento já é independente e não requer reformulação. Portanto, a resposta é:",
    "A pergunta de acompanhamento não contém contexto relevante para a busca em documentos, portanto, não há necessidade de reformulação. A resposta é:",
    'A pergunta de acompanhamento "o que diz a página 45?" já é independente, pois contém todo o contexto necessário para busca em documentos. Portanto, a resposta é:',
    "A pergunta de acompanhamento não precisa ser reformulada, pois já é uma pergunta independente e clara. Portanto, a resposta é:",
])
def test_comentario_sobre_a_tarefa_nunca_vira_query(saida_llm):
    assert _sanitize_condensed(saida_llm, ORIGINAL) == ORIGINAL


def test_comentario_seguido_da_pergunta_aproveita_a_pergunta():
    saida = "A pergunta já é independente. Portanto, a resposta é:\nO que diz a página 45 do documento?"
    assert _sanitize_condensed(saida, ORIGINAL) == "O que diz a página 45 do documento?"


@pytest.mark.parametrize("saida_llm, esperado", [
    # Reformulação legítima de pergunta de acompanhamento (observada ao vivo).
    ("Qual é o valor do contrato 045/2024?", "Qual é o valor do contrato 045/2024?"),
    # BUG-COND-2 continua coberto.
    ('Pergunta independente: "Qual a vigência do contrato 045/2024?"', "Qual a vigência do contrato 045/2024?"),
    # Pergunta sobre "resposta" no conteúdo não pode ser confundida com comentário.
    ("Qual a resposta do fornecedor à notificação de 12/03?", "Qual a resposta do fornecedor à notificação de 12/03?"),
])
def test_reformulacao_legitima_e_preservada(saida_llm, esperado):
    assert _sanitize_condensed(saida_llm, "e qual o valor dele?") == esperado
