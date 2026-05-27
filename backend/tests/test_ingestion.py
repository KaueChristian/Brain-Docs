import pytest
from fastapi.testclient import TestClient
from main import app
import os

client = TestClient(app)

@pytest.fixture
def teste_pdf(tmp_path):
    pdf_path = tmp_path / "test.pdf"
    with open(pdf_path, "wb") as f:
        f.write(b"%PDF-1.4 pdf pra teste")
    return pdf_path

@pytest.fixture
def teste_csv(tmp_path):
    csv_path = tmp_path / "test.csv"
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("col1,col2\n1,2\n3,4")
    return csv_path

def test_ingest_single_pdf(teste_pdf):
    with open(teste_pdf, "rb") as f:
        response = client.post("/api/ingest", files=[("files", ("test.pdf", f, "application/pdf"))])
    
    data = response.json()
    print(f"\n  [ENTRADA]  1 arquivo: test.pdf")
    print(f"  [STATUS]   HTTP {response.status_code} | resultado: {data.get('status')}")
    for r in data.get("results", []):
        print(f"  [ARQUIVO]  {r['filename']} -> {r['status']} | {r.get('message', '')} | paginas: {r.get('pages_processed', '-')}")

    assert response.status_code == 200
    assert data["status"] == "success"
    assert len(data["results"]) == 1
    assert data["results"][0]["filename"] == "test.pdf"

def test_ingest_single_csv(teste_csv):
    with open(teste_csv, "rb") as f:
        response = client.post("/api/ingest", files=[("files", ("test.csv", f, "text/csv"))])
    
    data = response.json()
    print(f"\n  [ENTRADA]  1 arquivo: test.csv")
    print(f"  [STATUS]   HTTP {response.status_code} | resultado: {data.get('status')}")
    for r in data.get("results", []):
        print(f"  [ARQUIVO]  {r['filename']} -> {r['status']} | {r.get('message', '')}")

    assert response.status_code == 200
    assert data["status"] == "success"
    assert len(data["results"]) == 1
    assert data["results"][0]["status"] == "success"
    assert data["results"][0]["filename"] == "test.csv"
    assert "estruturado" in data["results"][0]["message"].lower()

def test_ingest_multiple_files(teste_pdf, teste_csv):
    with open(teste_pdf, "rb") as f_pdf, open(teste_csv, "rb") as f_csv:
        response = client.post(
            "/api/ingest", 
            files=[
                ("files", ("test.pdf", f_pdf, "application/pdf")),
                ("files", ("test.csv", f_csv, "text/csv"))
            ]
        )
    
    data = response.json()
    print(f"\n  [ENTRADA]  2 arquivos simultâneos: test.pdf + test.csv")
    print(f"  [STATUS]   HTTP {response.status_code} | resultado: {data.get('status')}")
    for r in data.get("results", []):
        print(f"  [ARQUIVO]  {r['filename']} -> {r['status']} | {r.get('message', '')}")

    assert response.status_code == 200
    assert data["status"] == "success"
    assert len(data["results"]) == 2
    filenames = [res["filename"] for res in data["results"]]
    assert "test.pdf" in filenames
    assert "test.csv" in filenames

def test_ingest_no_files():
    response = client.post("/api/ingest")
    print(f"\n  [ENTRADA]  Nenhum arquivo enviado")
    print(f"  [STATUS]   HTTP {response.status_code} | esperado: 422 Unprocessable Entity")
    assert response.status_code == 422
