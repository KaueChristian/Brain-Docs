"""
Testes dos demais itens da Etapa 7 / Onda 3 remanescente:
- REC-5: índice em memória no `PersistentDocStore` (elimina I/O bloqueante O(n));
- REC-7: órfãos não alimentam o BM25 + rotina `reconciliar_orfaos`;
- ING-5: paginação e rastreio de linhas em arquivos TXT (`\\f` + `linha_inicial`/`linha_final`);
- ING-6: remoção do `time.sleep` artificial na ingestão (`JSONAgent`);
- ING-7: proteção contra path traversal também em `save_structured_file` (CSV/JSON).
"""

import builtins
import io
import json
import os
import time
from unittest.mock import MagicMock

import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding

from core.config import settings
from data_processing import coord_store, pandas_calc, unidades, vector_ops
from data_processing.chunker import construir_documentos_pai_de_texto
from data_processing.vector_ops import PersistentDocStore
from main import app
from parsers.json_parser import JSONAgent
from parsers.txt_parser import TXTAgent


# --------------------------------------------------------------------------
# REC-5: índice em memória (zero I/O de JSON por consulta)
# --------------------------------------------------------------------------


def test_rec5_indice_em_memoria_elimina_io_de_disco_nas_consultas(tmp_path, monkeypatch):
    ds = PersistentDocStore(str(tmp_path / "parents"))
    monkeypatch.setattr(vector_ops, "_store", ds)

    pares = [
        (
            f"doc-{i}",
            Document(
                page_content=f"Conteúdo do documento-pai {i}",
                metadata={
                    "nome_arquivo": f"CONTRATO_{i:03d}_2024.pdf",
                    "pagina": (i % 10) + 1,
                    "paginas": str((i % 10) + 1),
                    "pagina_inicial": (i % 10) + 1,
                    "pagina_final": (i % 10) + 1,
                    "nivel_acesso": "interno",
                },
            ),
        )
        for i in range(60)
    ]
    ds.mset(pares)

    # Conta aberturas de arquivo .json em `parents/` durante lookups repetidos
    aberturas = []
    open_real = builtins.open

    def open_espiao(path, *args, **kwargs):
        if str(path).startswith(str(tmp_path / "parents")):
            aberturas.append(str(path))
        return open_real(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", open_espiao)

    for _ in range(10):
        assert vector_ops.detect_filename_mention("o que diz o contrato 045/2024?") == "CONTRATO_045_2024.pdf"
        docs_p3 = vector_ops.get_documents_by_page(3)
        assert len(docs_p3) == 6
        assert len(ds.arquivos()) == 60
        assert ds.chaves_do_arquivo("CONTRATO_010_2024.pdf") == ["doc-10"]

    # Zero leituras em disco: tudo servido do índice em memória!
    assert aberturas == []


def test_rec5_sincroniza_automaticamente_com_alteracao_externa_em_disco(tmp_path):
    ds = PersistentDocStore(str(tmp_path / "parents"))
    ds.mset([("p1", Document(page_content="um", metadata={"nome_arquivo": "a.pdf", "pagina": 1}))])
    assert ds.arquivos() == {"a.pdf"}

    # Simula processo externo (ex.: reindex.py) gravando arquivo novo direto em disco
    time.sleep(0.02)
    with open(tmp_path / "parents" / "p2.json", "w", encoding="utf-8") as f:
        json.dump({"page_content": "dois", "metadata": {"nome_arquivo": "b.pdf", "pagina": 2}}, f)

    assert ds.arquivos() == {"a.pdf", "b.pdf"}
    assert ds.chaves_da_pagina(2) == ["p2"]


# --------------------------------------------------------------------------
# REC-7: órfãos não alimentam BM25 + reconciliação
# --------------------------------------------------------------------------


def test_rec7_orfaos_nao_alimentam_bm25_e_reconciliacao_limpa_stores(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "COORD_STORE_DIR", str(tmp_path / "coords"))

    vs = Chroma(
        collection_name="teste_rec7",
        embedding_function=DeterministicFakeEmbedding(size=16),
        persist_directory=str(tmp_path / "chroma"),
    )
    ds = PersistentDocStore(str(tmp_path / "parents"))
    monkeypatch.setattr(vector_ops, "get_vector_store", lambda: vs)
    monkeypatch.setattr(vector_ops, "_store", ds)
    vector_ops.invalidate_bm25_cache()

    # Documento íntegro (presente no Chroma e no docstore)
    ds.mset([("ativo-1", Document(page_content="clausula de garantia valida", metadata={"nome_arquivo": "valido.pdf"}))])
    vs.add_documents(
        [Document(page_content="clausula de garantia valida", metadata={"nome_arquivo": "valido.pdf", "doc_id": "ativo-1"})],
        ids=["ativo-1-f"],
    )

    # Pai órfão (só no docstore, 0 fatias no Chroma)
    ds.mset([("orfao-pai", Document(page_content="termo FANTASMAORFAO exclusivo", metadata={"nome_arquivo": "fantasma.pdf"}))])

    # Filho órfão (só no Chroma, pai não existe no docstore)
    vs.add_documents(
        [Document(page_content="filho sem pai", metadata={"nome_arquivo": "sumido.pdf", "doc_id": "pai-inexistente"})],
        ids=["filho-orfao-1"],
    )

    # Coordenadas órfãs
    dir_coord = coord_store._dir_arquivo("fantasma.pdf")
    os.makedirs(dir_coord, exist_ok=True)
    with open(os.path.join(dir_coord, "1.json"), "w", encoding="utf-8") as f:
        json.dump({"arquivo": "fantasma.pdf", "pagina": 1, "palavras": []}, f)

    # BM25 ignora o pai órfão
    bm25 = vector_ops.get_bm25_retriever()
    assert bm25 is not None
    assert [d.id for d in bm25.docs] == ["ativo-1"]
    assert vector_ops._bm25_orfaos_ignorados == 1

    # Reconciliação via rota limpa todos os órfãos preservando o íntegro
    r = TestClient(app).post("/api/governance/reconcile-orphans")
    assert r.status_code == 200
    rel = r.json()
    assert rel["pais_orfaos_removidos"] == 1
    assert rel["filhos_orfaos_removidos"] == 1
    assert rel["coordenadas_orfas_removidas"] == 1

    assert list(ds.yield_keys()) == ["ativo-1"]
    assert vs.get()["ids"] == ["ativo-1-f"]
    assert not os.path.isdir(dir_coord)
    vector_ops.invalidate_bm25_cache()


# --------------------------------------------------------------------------
# ING-5: página e linhas rastreadas em TXT
# --------------------------------------------------------------------------


def test_ing5_txt_com_form_feed_rastreia_paginas_e_linhas(tmp_path, monkeypatch):
    vs = Chroma(
        collection_name="teste_ing5",
        embedding_function=DeterministicFakeEmbedding(size=16),
        persist_directory=str(tmp_path / "chroma"),
    )
    ds = PersistentDocStore(str(tmp_path / "parents"))
    monkeypatch.setattr(vector_ops, "get_vector_store", lambda: vs)
    monkeypatch.setattr(vector_ops, "_store", ds)

    conteudo = (
        "CAPÍTULO I - DA INTRODUÇÃO\nArt. 1º Disposição da página um do texto normativo de auditoria.\n"
        "\f"
        "CAPÍTULO II - DAS OBRIGAÇÕES\nArt. 2º Disposição exclusiva da página dois do texto normativo.\n"
        "\f"
        "CAPÍTULO III - DAS SANÇÕES\nArt. 3º Disposição final da página três do texto normativo."
    )
    upload = UploadFile(file=io.BytesIO(conteudo.encode("utf-8")), filename="norma_interna.txt")
    res = TXTAgent(upload).process()

    assert res["status"] == "success"
    assert res["pages_processed"] == 3
    assert res["paginacao_txt"] == "form_feed"

    docs_p2 = vector_ops.get_documents_by_page(2, filename="norma_interna.txt")
    assert len(docs_p2) == 1
    assert "Página: 2" in docs_p2[0].page_content
    assert docs_p2[0].metadata["linha_inicial"] >= 1
    assert docs_p2[0].metadata["linha_final"] >= docs_p2[0].metadata["linha_inicial"]


def test_ing5_txt_sem_form_feed_mantem_pagina_unica_com_intervalo_de_linhas():
    texto = "\n".join(f"Linha {i}: conteúdo técnico do relatório de conformidade." for i in range(1, 25))
    docs = construir_documentos_pai_de_texto(texto, "notas.txt")
    assert len(docs) == 1
    assert docs[0].metadata["pagina"] == 1
    assert docs[0].metadata["paginacao_txt"] == "unica"
    assert docs[0].metadata["linha_inicial"] == 1
    assert docs[0].metadata["linha_final"] == 24


# --------------------------------------------------------------------------
# ING-6: sem `time.sleep` artificial na ingestão (`JSONAgent`)
# --------------------------------------------------------------------------


def test_ing6_json_agent_sem_time_sleep_e_sem_apagar_outros_documentos(tmp_path, monkeypatch):
    # Garante no código-fonte que `time.sleep` foi removido de `json_parser.py`
    caminho_json_parser = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "parsers",
        "json_parser.py",
    )
    fonte = open(caminho_json_parser, "r", encoding="utf-8").read()
    assert "time.sleep" not in fonte

    vs = Chroma(
        collection_name="teste_ing6",
        embedding_function=DeterministicFakeEmbedding(size=16),
        persist_directory=str(tmp_path / "chroma"),
    )
    ds = PersistentDocStore(str(tmp_path / "parents"))
    monkeypatch.setattr(vector_ops, "get_vector_store", lambda: vs)
    monkeypatch.setattr(vector_ops, "_store", ds)

    # Já existe outro arquivo indexado: JSONAgent NÃO pode destruir a coleção inteira!
    ds.mset([("outro-1", Document(page_content="contrato existente", metadata={"nome_arquivo": "outro.pdf"}))])
    vs.add_documents(
        [Document(page_content="contrato existente", metadata={"nome_arquivo": "outro.pdf", "doc_id": "outro-1"})],
        ids=["outro-1-f"],
    )

    payload = json.dumps({f"campo_{i}": f"valor_{i}" for i in range(12)}).encode("utf-8")
    upload = UploadFile(file=io.BytesIO(payload), filename="dados_auditoria.json")
    # Se `time.sleep` fosse chamado, este spy falharia imediatamente
    monkeypatch.setattr(time, "sleep", MagicMock(side_effect=AssertionError("time.sleep não pode ser chamado")))
    res = JSONAgent(upload).process()

    assert res["status"] == "success"
    assert "outro.pdf" in ds.arquivos()
    assert "dados_auditoria.json" in ds.arquivos()


# --------------------------------------------------------------------------
# ING-7: path traversal fechado em `save_structured_file` (CSV/JSON)
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "nome_malicioso",
    ["../escapou.csv", "..\\..\\escapou.csv", "sub/../../escapou.json", "/etc/passwd.csv"],
)
def test_ing7_save_structured_file_bloqueia_path_traversal(tmp_path, nome_malicioso):
    fora = tmp_path / "escapou.csv"
    salvo = pandas_calc.save_structured_file(b"a,b\n1,2\n", nome_malicioso)

    assert os.path.dirname(os.path.realpath(salvo)) == os.path.realpath(settings.STRUCTURED_DATA_DIR)
    assert not fora.exists()
    assert not (tmp_path / "escapou.json").exists()
