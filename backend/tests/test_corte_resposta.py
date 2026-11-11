"""
Parecer cortado no teto de tokens precisa ser declarado como cortado.

O llama3.1 entrou em laço de repetição (uma resposta de 28 min) e o backend
passou a limitar a geração em `OLLAMA_NUM_PREDICT`. O Ollama informa o corte
com `done_reason: "length"`; a resposta cortada ganha um aviso explícito em vez
de chegar à tela parecendo completa.

Desde a Etapa 3 (PRM-3) o modelo responde em JSON: cortado, o JSON chega
incompleto, e o parecer é montado com o que chegou — dizendo isso.
"""
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

from api import routes
from main import app
from tests.apoio import parecer_json, recuperacao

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
    # O histórico abaixo é só a pergunta atual repetida (como a tela mandava):
    # o CTX-2 a remove, então não há reescrita e a única chamada é a síntese.
    llm.invoke.side_effect = [resposta_llm]
    doc = Document(page_content="CLÁUSULA TERCEIRA - DA VIGÊNCIA ...",
                   metadata={"nome_arquivo": "CONTRATO_045_2024.pdf", "pagina": 2})
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.recuperar_documentos", return_value=recuperacao(doc)):
        return client.post("/api/chat", json={"question": "Qual a vigência?", "history": [
            {"role": "user", "content": "Qual a vigência?"}]}).json()


def test_resposta_cortada_recebe_aviso():
    cortado = '{"parecer": "Desvios Materiais Desvios Materiais Desvios'
    data = _chat_semantico(_mensagem(cortado, "length"))
    assert "Parecer interrompido" in data["answer"]
    assert str(routes.settings.OLLAMA_NUM_PREDICT) in data["answer"]
    # o que chegou a ser gerado aparece, e a recuperação do JSON incompleto é declarada
    assert "Desvios Materiais Desvios" in data["answer"]
    assert "veio incompleta" in data["answer"]


def test_resposta_completa_nao_recebe_aviso():
    data = _chat_semantico(_mensagem(parecer_json("Vigência até 31/12/2025."), "stop"))
    assert "Parecer interrompido" not in data["answer"]
    assert "Vigência até 31/12/2025." in data["answer"]
    assert data["parecer"]["parecer"] == "Vigência até 31/12/2025."
