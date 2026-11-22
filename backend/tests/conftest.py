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
    monkeypatch.setattr(settings, "AUDIT_LOG_DIR", str(tmp_path / "audit_logs"))
    # O dossiê pergunta ao Ollama o digest do modelo; nos testes isso só gastaria
    # o timeout de rede (e dependeria de o Ollama estar no ar).
    monkeypatch.setattr("api.routes.obter_digest_modelo", lambda *_a, **_k: None)
    # Idem para a chamada crua que isola a síntese do cache de prompt: é HTTP
    # direto ao Ollama. Quem testa a ordem "isolar -> sintetizar" troca este
    # no-op por um gravador (ver `test_isolar_sintese.py`).
    monkeypatch.setattr("api.routes.isolar_sintese", lambda *_a, **_k: True)
    monkeypatch.setattr("data_processing.reproducibility.isolar_sintese", lambda *_a, **_k: True)


@pytest.fixture(autouse=True)
def registro_de_normas_vazio(monkeypatch):
    """
    Diferencial #2: o registro de normas do acervo (quem revogou quem) lê o
    docstore de verdade. Nos testes ele começa vazio, para nenhum teste de
    consulta depender do que está indexado na máquina de quem roda -- o contrato
    do corpus, por exemplo, está vencido desde 31/12/2025 e acrescentaria um aviso
    a todo parecer. Quem testa o registro troca este por um próprio.
    """
    monkeypatch.setattr("data_processing.vigencia_acervo._registro", lambda: {})


@pytest.fixture(autouse=True)
def unidades_de_um_indice_vazio(tmp_path, monkeypatch):
    """
    Diferenciais #1, #4 e #5: as análises leem o texto inteiro dos documentos no
    docstore de verdade. Nos testes ele começa vazio (como o registro acima);
    quem testa uma análise monta o próprio índice (`tests/apoio_analises.py`).
    """
    from data_processing import unidades
    from data_processing.vector_ops import PersistentDocStore

    vazio = PersistentDocStore(str(tmp_path / "pais_vazio"))
    monkeypatch.setattr(unidades, "_docstore", lambda: vazio)
    monkeypatch.setitem(unidades._cache, "carimbo", None)
