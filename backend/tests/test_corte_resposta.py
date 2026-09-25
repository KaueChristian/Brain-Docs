"""
Parecer cortado no teto de tokens precisa ser declarado como cortado.

O llama3.1 entrou em laço de repetição (uma resposta de 28 min) e o backend
passou a limitar a geração em `OLLAMA_NUM_PREDICT`. O Ollama informa o corte
com `done_reason: "length"`; a resposta cortada ganha um aviso explícito em vez
de chegar à tela parecendo completa.
"""
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

from api import routes
from main import app

client = TestClient(app)


def _mensagem(texto, done_reason):
    return AIMessage(content=texto, response_metadata={"done_reason": done_reason})


def test_foi_cortada_le_o_done_reason_do_ollama():
    assert routes._foi_cortada(_mensagem("...", "length")) is True
    assert routes._foi_cortada(_mensagem("...", "stop")) is False
    assert routes._foi_cortada(AIMessage(content="sem metadado")) is False


def _chat_semantico(resposta_llm):
    llm = MagicMock()
    decisao = MagicMock(destination="SEMANTIC", reasoning="teste")
    llm.with_structured_output.return_value.invoke.return_value = decisao
    llm.invoke.side_effect = [AIMessage(content="pergunta reformulada"), resposta_llm]
    doc = Document(page_content="CLÁUSULA TERCEIRA - DA VIGÊNCIA ...",
                   metadata={"nome_arquivo": "CONTRATO_045_2024.pdf", "pagina": 2})
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.retrieve_relevant_documents", return_value=[doc]):
        return client.post("/api/chat", json={"question": "Qual a vigência?", "history": [
            {"role": "user", "content": "Qual a vigência?"}]}).json()


def test_resposta_cortada_recebe_aviso():
    data = _chat_semantico(_mensagem("## Parecer\nDesvios Materiais Desvios Materiais", "length"))
    assert "Parecer interrompido" in data["answer"]
    assert str(routes.settings.OLLAMA_NUM_PREDICT) in data["answer"]


def test_resposta_completa_nao_recebe_aviso():
    data = _chat_semantico(_mensagem("## Parecer\nVigência até 31/12/2025.", "stop"))
    assert "Parecer interrompido" not in data["answer"]
    assert data["answer"].endswith("31/12/2025.")
