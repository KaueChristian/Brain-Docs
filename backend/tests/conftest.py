"""
Configuração compartilhada dos testes do Brain-Docs.
"""
import pytest
from main import app
from core.config import settings


@pytest.fixture(autouse=True)
def pastas_de_dados_temporarias(tmp_path, monkeypatch):
    """
    Nenhum teste grava nas pastas de dados reais.

    `test_ingestion.py` envia `test.pdf` e `test.csv` para `/api/ingest`, que os
    gravava em `data/raw_pdfs/` e `data/structured/` -- o acervo de verdade. O
    `test.csv` virava planilha "carregada", o roteador passava a mandar
    perguntas sobre o PDF para o agente Pandas e o fallback do CTX-4 (TABULAR
    sem planilha -> SEMANTIC) nunca disparava. Os dois caminhos são lidos em
    `settings` na hora da chamada, então basta apontá-los para um diretório
    temporário por teste.
    """
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path / "raw_pdfs"))
    monkeypatch.setattr(settings, "STRUCTURED_DATA_DIR", str(tmp_path / "structured"))
    monkeypatch.setattr(settings, "INGEST_JOURNAL_DIR", str(tmp_path / "ingest_journal"))
