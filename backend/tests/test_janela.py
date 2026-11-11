"""
CTX-1 (orçamento contado) e CTX-2 (histórico limitado).

Antes da Etapa 3: a tela mandava a conversa inteira com a pergunta atual
repetida no fim, o histórico ia sem limite para roteador, reescrita e síntese,
e o contexto documental era cortado numa reserva fixa que não sabia o tamanho
do histórico (medido: ~6.800 tokens de entrada só com 4 turnos).
"""
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from api.janela import (
    conclusao_do_parecer,
    conferir_janela,
    limite_de_entrada,
    orcamento_do_contexto,
    preparar_historico,
)
from api.models import ChatMessage
from core.config import settings
from data_processing.token_utils import count_tokens
from main import app
from tests.apoio import parecer_json, recuperacao

PARECER_ANTIGO = """## Parecer

A vigência vai até 31/12/2025.

**Estado da evidência:** EVIDÊNCIA DIRETA

> **Verificação automática:**
> - algo corrigido

## Base Normativa

- CONTRATO_045_2024.pdf — Página 2: “O presente contrato terá vigência até 31/12/2025”

## Desvios Materiais

Nenhum desvio material identificado.

## Relação de Evidências

- CONTRATO_045_2024.pdf — Página 2"""


def _m(role, content):
    return ChatMessage(role=role, content=content)


def test_pergunta_atual_repetida_no_fim_do_historico_e_removida():
    h = preparar_historico([_m("user", "Qual a vigência?")], "qual a  vigência ?")
    assert h.mensagens == [] and h.duplicata_removida


def test_parecer_anterior_entra_so_pela_conclusao():
    assert conclusao_do_parecer(PARECER_ANTIGO) == (
        "A vigência vai até 31/12/2025.\n\n**Estado da evidência:** EVIDÊNCIA DIRETA"
    )
    h = preparar_historico([_m("user", "vigência?"), _m("ai", PARECER_ANTIGO)], "e o valor?")
    assert "Página 2" not in h.mensagens[1].content  # citação de um contexto que não está no prompt atual
    assert h.pareceres_resumidos == 1


def test_historico_respeita_o_limite_de_mensagens_e_comeca_por_pergunta(monkeypatch):
    monkeypatch.setattr(settings, "HISTORY_MAX_MESSAGES", 3)
    conversa = []
    for i in range(5):
        conversa += [_m("user", f"pergunta {i}"), _m("ai", f"resposta {i}")]
    h = preparar_historico(conversa, "nova")
    # 3 mais recentes seriam [resposta 3, pergunta 4, resposta 4]; uma resposta
    # sem a pergunta dela é descartada
    assert [m.content for m in h.mensagens] == ["pergunta 4", "resposta 4"]
    assert h.recebidas == 10


def test_historico_respeita_o_limite_de_tokens(monkeypatch):
    monkeypatch.setattr(settings, "HISTORY_TOKEN_BUDGET", 60)
    longa = "palavra " * 40
    h = preparar_historico([_m("user", longa), _m("ai", longa), _m("user", "curta"), _m("ai", "ok")], "nova")
    assert [m.content for m in h.mensagens] == ["curta", "ok"]
    assert h.tokens <= 60


def test_orcamento_desconta_o_historico_e_o_teto_da_resposta():
    sem = orcamento_do_contexto("instruções", [], "pergunta")
    hist = [_m("user", "x " * 300), _m("ai", "y " * 300)]
    com = orcamento_do_contexto("instruções", hist, "pergunta")
    assert sem - com >= count_tokens("x " * 300) + count_tokens("y " * 300)
    # o que o modelo pode ler cabe na janela junto com a resposta inteira
    assert int((sem + count_tokens("instruções") + count_tokens("pergunta")) * settings.TOKENIZER_BIAS_FACTOR) \
        <= settings.OLLAMA_NUM_CTX - settings.OLLAMA_NUM_PREDICT


def test_conferir_janela_acusa_prompt_que_nao_cabe():
    ok = conferir_janela("curto", [], "p")
    assert ok["cabe_na_janela"] and ok["limite_entrada"] == limite_de_entrada()
    estouro = conferir_janela("palavra " * (settings.OLLAMA_NUM_CTX + 10), [], "p")
    assert not estouro["cabe_na_janela"]


def test_rota_prepara_o_historico_antes_do_roteador_e_da_sintese():
    client = TestClient(app)
    llm = MagicMock()
    vistos = {}

    def roteador(prompt):
        vistos["roteador"] = prompt
        return MagicMock(destination="SEMANTIC", reasoning="r")

    llm.with_structured_output.return_value.invoke.side_effect = roteador
    llm.invoke.side_effect = [
        MagicMock(content="Qual o valor do contrato 045/2024?"),               # reescrita
        MagicMock(content=parecer_json("R$ 248.500,00"), response_metadata={}),  # síntese
    ]
    doc = MagicMock(page_content="Valor global R$ 248.500,00", metadata={"nome_arquivo": "c.pdf", "pagina": 1})
    historico = [
        {"role": "user", "content": "Qual a vigência?"},
        {"role": "ai", "content": PARECER_ANTIGO},
        {"role": "user", "content": "E o valor?"},  # a tela repetia a pergunta atual
    ]
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.recuperar_documentos", return_value=recuperacao(doc)):
        res = client.post("/api/chat", json={"question": "E o valor?", "history": historico})

    assert res.status_code == 200
    assert "Relação de Evidências" not in vistos["roteador"]   # parecer reduzido à conclusão
    assert vistos["roteador"].count("E o valor?") == 1         # sem a repetição
    mensagens_sintese = llm.invoke.call_args_list[1].args[0]
    assert [type(m).__name__ for m in mensagens_sintese] == ["SystemMessage", "HumanMessage", "AIMessage", "HumanMessage"]
    assert "Página 2" not in mensagens_sintese[2].content
