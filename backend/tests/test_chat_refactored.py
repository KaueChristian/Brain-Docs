import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
from main import app
from api.models import ChatRequest, ChatResponse, ChatMessage
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from tests.apoio import parecer_json, recuperacao

client = TestClient(app)

@pytest.fixture
def mock_llm():
    with patch("api.routes.get_llm") as mock:
        mock_llm_instance = MagicMock()
        mock.return_value = mock_llm_instance
        yield mock_llm_instance

@pytest.fixture
def mock_retriever():
    # Até a Etapa 3 este fixture trocava `get_parent_document_retriever`, que a
    # rota já não usava: os dois testes abaixo tocavam o índice e o Ollama de
    # verdade e falhavam desde 10/09 (§6 do PROJECT_CONTEXT). Agora troca a
    # função que a rota chama de fato.
    with patch("api.routes.recuperar_documentos") as mock:
        yield mock

@pytest.fixture
def mock_pandas_calc():
    with patch("api.routes.run_tabular_query") as mock:
        yield mock

@pytest.fixture
def planilha_carregada():
    # Sem planilha, o CTX-4 reclassifica TABULAR -> SEMANTIC (correto). Este
    # teste só passava porque o `test.csv` do test_ingestion ficava gravado na
    # pasta real de dados; a pré-condição agora é declarada, não herdada do disco.
    with patch("api.routes.get_all_dataframes", return_value=[MagicMock()]):
        yield

def test_chat_tabular_route(mock_llm, mock_pandas_calc, planilha_carregada):
    mock_decision = MagicMock()
    mock_decision.destination = "TABULAR"
    mock_decision.reasoning = "Test tabular query"
    
    mock_structured_llm = MagicMock()
    mock_structured_llm.invoke.return_value = mock_decision
    mock_llm.with_structured_output.return_value = mock_structured_llm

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
    mock_decision = MagicMock()
    mock_decision.destination = "SEMANTIC"
    mock_decision.reasoning = "Test semantic query"
    
    mock_structured_llm = MagicMock()
    mock_structured_llm.invoke.return_value = mock_decision
    mock_llm.with_structured_output.return_value = mock_structured_llm

    mock_doc = MagicMock()
    mock_doc.page_content = "O contrato 001/2024 foi assinado em Janeiro."
    mock_doc.metadata = {
        "nome_arquivo": "contrato.pdf",
        "pagina": 5
    }
    mock_retriever.return_value = recuperacao(mock_doc)

    mock_synth_res = MagicMock()
    mock_synth_res.content = parecer_json(
        "O contrato 001/2024 foi assinado em Janeiro de 2024.",
        base=[("contrato.pdf", 5, "O contrato 001/2024 foi assinado em Janeiro.", "data de assinatura")],
    )
    mock_synth_res.response_metadata = {"done_reason": "stop"}
    mock_llm.invoke.return_value = mock_synth_res
    
    payload = {
        "question": "quando foi assinado o contrato 001/2024?",
        "history": [
            {"role": "user", "content": "Olá"},
            {"role": "ai", "content": "Olá, sou o assistente de auditoria."}
        ]
    }
    
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "O contrato 001/2024 foi assinado em Janeiro de 2024." in data["answer"]
    # PRM-3: a citação foi conferida contra o trecho que entrou no contexto
    evidencia = data["parecer"]["base_normativa"][0]
    assert evidencia["verificacao"]["situacao"] == "conferido"
    assert evidencia["arquivo"] == "contrato.pdf" and evidencia["pagina"] == 5
    assert len(data["sources"]) == 1
    assert data["sources"][0]["filename"] == "contrato.pdf"
    assert data["sources"][0]["page"] == 5
    assert data["sources"][0]["content"] == "O contrato 001/2024 foi assinado em Janeiro."
    assert data["logs"] == []

def test_chat_hybrid_route(mock_llm, mock_retriever, mock_pandas_calc):
    mock_decision = MagicMock()
    mock_decision.destination = "HYBRID"
    mock_decision.reasoning = "Test hybrid query"
    
    mock_structured_llm = MagicMock()
    mock_structured_llm.invoke.return_value = mock_decision
    mock_llm.with_structured_output.return_value = mock_structured_llm

    mock_doc = MagicMock()
    mock_doc.page_content = "Valor total limite do contrato: R$ 100.000,00."
    mock_doc.metadata = {
        "nome_arquivo": "edital.pdf",
        "pagina": "3"
    }
    mock_retriever.return_value = recuperacao(mock_doc)

    mock_pandas_calc.return_value = {
        "answer": "A soma das notas fiscais na planilha é R$ 95.000,00.",
        "logs": ["df['valor'].sum()"]
    }

    mock_synth_res = MagicMock()
    mock_synth_res.content = parecer_json(
        "Sim, o valor limite do contrato é de R$ 100.000,00 e a soma das notas fiscais na planilha é de R$ 95.000,00, estando abaixo do limite.",
        base=[("edital.pdf", 3, "Valor total limite do contrato: R$ 100.000,00.", "limite"),
              ("RESULTADO_DO_CALCULO", 0, "A soma das notas fiscais na planilha é R$ 95.000,00.", "soma")],
    )
    mock_synth_res.response_metadata = {"done_reason": "stop"}
    mock_llm.invoke.return_value = mock_synth_res
    
    payload = {
        "question": "o total das notas bate com o limite do contrato?",
        "history": []
    }
    
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "abaixo do limite" in data["answer"]
    # o resultado do Pandas também é citável e conferível (pseudo-documento do HYBRID)
    situacoes = [e["verificacao"]["situacao"] for e in data["parecer"]["base_normativa"]]
    assert situacoes == ["conferido", "conferido"]
    assert len(data["sources"]) == 1
    assert data["sources"][0]["filename"] == "edital.pdf"
    assert data["sources"][0]["page"] == 3
    assert len(data["logs"]) == 1
    assert data["logs"][0] == "df['valor'].sum()"
