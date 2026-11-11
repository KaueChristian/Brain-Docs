"""
REC-2 (limiar de relevância e abstenção real), REC-3 (BM25 sem `text.split()`)
e REC-4 (menção a arquivo sem falso positivo).

A recuperação roda de verdade (Chroma + BM25 em diretório temporário). Os
embeddings são falsos e controlados: cada texto vira um vetor conhecido, então
a similaridade de cada documento com a pergunta é escolhida pelo teste.
"""
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from core.config import settings
from data_processing import vector_ops
from data_processing.vector_ops import PersistentDocStore, bm25_preprocess, detect_filename_mention
from main import app


class EmbeddingsPorPalavra(Embeddings):
    """Vetor = presença de cada palavra-chave: semelhança controlada pelo teste."""
    CHAVES = ["vigencia", "contrato", "multa", "bolo", "cenoura"]

    def _vetor(self, texto):
        t = vector_ops._normalize_str(texto)
        v = [1.0 if c in t else 0.0 for c in self.CHAVES]
        return v if any(v) else [0.0, 0.0, 0.0, 0.0, 0.1]

    def embed_documents(self, texts):
        return [self._vetor(t) for t in texts]

    def embed_query(self, text):
        return self._vetor(text)


@pytest.fixture
def acervo(tmp_path, monkeypatch):
    vs = Chroma(
        collection_name="teste_relevancia",
        embedding_function=EmbeddingsPorPalavra(),
        persist_directory=str(tmp_path / "chroma"),
        collection_metadata={"hnsw:space": "cosine"},
    )
    ds = PersistentDocStore(str(tmp_path / "parents"))
    monkeypatch.setattr(vector_ops, "get_vector_store", lambda: vs)
    monkeypatch.setattr(vector_ops, "_store", ds)
    monkeypatch.setattr(settings, "INGEST_JOURNAL_DIR", str(tmp_path / "journal"))

    def indexar(pid, nome, texto, paginas="1"):
        ds.mset([(pid, Document(page_content=texto, metadata={"nome_arquivo": nome, "paginas": paginas,
                                                              "pagina_inicial": int(paginas.split(",")[0]),
                                                              "pagina_final": int(paginas.split(",")[-1])}))])
        vs.add_documents([Document(page_content=texto, metadata={"nome_arquivo": nome, "doc_id": pid})], ids=[f"{pid}-f"])

    indexar("p1", "CONTRATO_045_2024.pdf", "Contrato 045/2024: a vigência do contrato vai até 31/12/2025.", "1,2")
    indexar("p2", "documento.pdf", "Material didático: papéis de trabalho e documentação da auditoria.", "7")
    vector_ops.invalidate_bm25_cache()
    yield vs, ds
    vector_ops.invalidate_bm25_cache()


def test_pergunta_sem_documento_pertinente_nao_recupera_nada(acervo):
    rec = vector_ops.recuperar_documentos("Qual a receita de bolo de cenoura?")
    assert rec.abstencao
    assert rec.candidatos and all(not c.pertinente for c in rec.candidatos)
    assert all(c.motivo == "abaixo do limiar" for c in rec.candidatos)


def test_pergunta_pertinente_recupera_so_o_que_passa_no_limiar(acervo):
    rec = vector_ops.recuperar_documentos("Qual a vigência do contrato 045/2024?")
    assert [d.metadata["nome_arquivo"] for d in rec.docs] == ["CONTRATO_045_2024.pdf"]
    resumo = rec.resumo()
    assert resumo["limiares"]["relevancia_min"] == settings.RELEVANCE_MIN_SCORE
    por_arquivo = {c["arquivo"]: c for c in resumo["candidatos"]}
    assert por_arquivo["CONTRATO_045_2024.pdf"]["pertinente"]
    assert not por_arquivo.get("documento.pdf", {"pertinente": False})["pertinente"]


def test_pagina_pedida_entra_mesmo_abaixo_do_limiar(acervo):
    rec = vector_ops.recuperar_documentos("o que diz a página 7?")
    assert [d.metadata["nome_arquivo"] for d in rec.docs] == ["documento.pdf"]
    assert rec.candidatos[0].motivo == "página pedida na pergunta"


def test_falha_da_bm25_vira_degradacao_registrada_nao_silencio(acervo, monkeypatch):
    monkeypatch.setattr(vector_ops, "get_bm25_retriever", MagicMock(side_effect=ImportError("rank_bm25")))
    rec = vector_ops.recuperar_documentos("vigência do contrato")
    assert any("BM25" in d and "rank_bm25" in d for d in rec.degradacoes)
    assert rec.resumo()["degradacoes"] == rec.degradacoes


def test_rota_se_abstem_sem_chamar_o_modelo_de_sintese(acervo):
    client = TestClient(app)
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.return_value = MagicMock(destination="SEMANTIC", reasoning="r")
    with patch("api.routes.get_llm", return_value=llm):
        res = client.post("/api/chat/stream", json={"question": "Qual a receita de bolo de cenoura?"})
    assert '"type": "done"' in res.text
    llm.invoke.assert_not_called()
    llm.stream.assert_not_called()
    assert "ABSTENÇÃO" in res.text and "limiar de relevância" in res.text
    assert '"origem": "sistema"' in res.text


def test_abstencao_com_norma_inexistente_registra_o_achado(acervo):
    client = TestClient(app)
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.return_value = MagicMock(destination="SEMANTIC", reasoning="r")
    with patch("api.routes.get_llm", return_value=llm):
        dados = client.post("/api/chat", json={"question": "O que a Lei 9.999/2099 fala de bolo de cenoura?"}).json()
    desvios = dados["parecer"]["desvios_materiais"]
    assert desvios and desvios[0]["tipo"] == "CITACAO_INEXISTENTE" and "9.999/2099" in desvios[0]["descricao"]


# ---------------------------------------------------------------- REC-3


def test_bm25_normaliza_acento_caixa_e_pontuacao():
    assert bm25_preprocess("CLÁUSULA RESCISÃO.") == bm25_preprocess("clausula rescisao")
    assert "ing3marcador0115" in bm25_preprocess("...termo ING3MARCADOR0115.")
    assert {"1.203/2019", "1", "203", "2019"} <= set(bm25_preprocess("Resolução 1.203/2019"))


# ---------------------------------------------------------------- REC-4


@pytest.mark.parametrize("pergunta,esperado", [
    ("resuma o documento", None),                       # o falso positivo da auditoria
    ("o que diz a página 3 do documento?", None),
    ("o que diz a página 45 do documento.pdf?", "documento.pdf"),
    ("página 2 do contrato 045/2024", "CONTRATO_045_2024.pdf"),
    ("nos termos do contrato, qual o prazo?", None),
    ("página 1 da Resolução CFC nº 1.203/2009", "RESOLUCAO_CFC_1203_2009.pdf"),
    ("o que diz a governança na página 3?", "GOVERNANÇA.pdf"),
])
def test_mencao_a_arquivo(acervo, pergunta, esperado):
    _, ds = acervo
    for pid, nome in [("r", "RESOLUCAO_CFC_1203_2009.pdf"), ("g", "GOVERNANÇA.pdf"),
                      ("t", "TERMO DE COMPROMISSO - MG83503.pdf")]:
        ds.mset([(pid, Document(page_content="x", metadata={"nome_arquivo": nome}))])
    assert detect_filename_mention(pergunta) == esperado
