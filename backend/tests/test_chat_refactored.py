import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
from main import app
from api.models import ChatRequest, ChatResponse, ChatMessage
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

client = TestClient(app)

@pytest.fixture
def mock_llm():
    with patch("api.routes.get_llm") as mock:
        mock_llm_instance = MagicMock()
        mock.return_value = mock_llm_instance
        yield mock_llm_instance

@pytest.fixture
def mock_retriever():
    with patch("api.routes.get_parent_document_retriever") as mock:
        mock_retriever_instance = MagicMock()
        mock.return_value = mock_retriever_instance
        yield mock_retriever_instance

@pytest.fixture
def mock_pandas_calc():
    with patch("api.routes.run_tabular_query") as mock:
        yield mock

def test_chat_tabular_route(mock_llm, mock_pandas_calc):
    # Mock LLM decision: TABULAR
    mock_decision = MagicMock()
    mock_decision.destination = "TABULAR"
    mock_decision.reasoning = "Test tabular query"
    
    mock_structured_llm = MagicMock()
    mock_structured_llm.invoke.return_value = mock_decision
    mock_llm.with_structured_output.return_value = mock_structured_llm
    
    # Mock Pandas calc
    mock_pandas_calc.return_value = {
        "answer": "A média dos salários é R$ 5.000,00",
        "logs": ["df['salario'].mean()", "Result: 5000"]
    }
    
    payload = {
        "question": "qual a média de salários?",
        "history": []
    }
    
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["answer"] == "A média dos salários é R$ 5.000,00"
    assert data["sources"] == []
    assert len(data["logs"]) == 2
    assert "df['salario'].mean()" in data["logs"][0]

def test_chat_semantic_route(mock_llm, mock_retriever):
    # Mock LLM decision: SEMANTIC
    mock_decision = MagicMock()
    mock_decision.destination = "SEMANTIC"
    mock_decision.reasoning = "Test semantic query"
    
    mock_structured_llm = MagicMock()
    mock_structured_llm.invoke.return_value = mock_decision
    mock_llm.with_structured_output.return_value = mock_structured_llm
    
    # Mock de retriever docs
    mock_doc = MagicMock()
    mock_doc.page_content = "O contrato 001/2024 foi assinado em Janeiro."
    mock_doc.metadata = {
        "nome_arquivo": "contrato.pdf",
        "pagina": 5
    }
    mock_retriever.invoke.return_value = [mock_doc]
    
    # Mock LLM response synthesis
    mock_synth_res = MagicMock()
    mock_synth_res.content = "O contrato 001/2024 foi assinado em Janeiro de 2024."
    mock_llm.invoke.return_value = mock_synth_res
    
    payload = {
        "question": "quando foi assinado o contrato 001/2024?",
        "history": [
            {"role": "user", "content": "Olá"},
            {"role": "assistant", "content": "Olá, sou o assistente de auditoria."}
        ]
    }
    
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["answer"] == "O contrato 001/2024 foi assinado em Janeiro de 2024."
    assert len(data["sources"]) == 1
    assert data["sources"][0]["filename"] == "contrato.pdf"
    assert data["sources"][0]["page"] == 5
    assert data["sources"][0]["content"] == "O contrato 001/2024 foi assinado em Janeiro."
    assert data["logs"] == []

def test_chat_hybrid_route(mock_llm, mock_retriever, mock_pandas_calc):
    # Mock LLM decision: HYBRID
    mock_decision = MagicMock()
    mock_decision.destination = "HYBRID"
    mock_decision.reasoning = "Test hybrid query"
    
    mock_structured_llm = MagicMock()
    mock_structured_llm.invoke.return_value = mock_decision
    mock_llm.with_structured_output.return_value = mock_structured_llm
    
    # Mock de retriever docs
    mock_doc = MagicMock()
    mock_doc.page_content = "Valor total limite do contrato: R$ 100.000,00."
    mock_doc.metadata = {
        "nome_arquivo": "edital.pdf",
        "pagina": "3"
    }
    mock_retriever.invoke.return_value = [mock_doc]
    
    # Mock de pandas
    mock_pandas_calc.return_value = {
        "answer": "A soma das notas fiscais na planilha é R$ 95.000,00.",
        "logs": ["df['valor'].sum()"]
    }
    
    # mock LLM hybrid
    mock_synth_res = MagicMock()
    mock_synth_res.content = "Sim, o valor limite do contrato é de R$ 100.000,00 e a soma das notas fiscais na planilha é de R$ 95.000,00, estando abaixo do limite."
    mock_llm.invoke.return_value = mock_synth_res
    
    payload = {
        "question": "o total das notas bate com o limite do contrato?",
        "history": []
    }
    
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "abaixo do limite" in data["answer"]
    assert len(data["sources"]) == 1
    assert data["sources"][0]["filename"] == "edital.pdf"
    assert data["sources"][0]["page"] == 3
    assert len(data["logs"]) == 1
    assert data["logs"][0] == "df['valor'].sum()"
