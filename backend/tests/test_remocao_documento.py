"""
Remocao de documento e cancelamento de indexacao.

A propriedade que importa e uma so: depois de remover (ou cancelar), NAO sobra
nada do arquivo em nenhum store -- senao o modelo responde com base em um
documento que o usuario apagou. Os testes usam Chroma real (em diretorio
temporario) com embeddings deterministicos, para nao depender do Ollama.
"""
import os
import threading

import pytest
from fastapi.testclient import TestClient
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding

from core.config import settings
from data_processing import coord_store, document_ops, ingest_control, vector_ops
from data_processing.ingest_control import IngestCancelled
from data_processing.vector_ops import PersistentDocStore
from main import app


@pytest.fixture
def stores(tmp_path, monkeypatch):
    """Chroma + parent_store + coords_store + diario, todos em diretorio temporario."""
    monkeypatch.setattr(settings, "COORD_STORE_DIR", str(tmp_path / "coords"))
    monkeypatch.setattr(settings, "INGEST_JOURNAL_DIR", str(tmp_path / "journal"))

    vs = Chroma(
        collection_name="teste_remocao",
        embedding_function=DeterministicFakeEmbedding(size=16),
        persist_directory=str(tmp_path / "chroma"),
    )
    ds = PersistentDocStore(str(tmp_path / "parents"))

    monkeypatch.setattr(vector_ops, "get_vector_store", lambda: vs)
    monkeypatch.setattr(vector_ops, "_store", ds)
    return vs, ds


def _indexar(vs, ds, nome, n_pais=2, filhos_por_pai=3, com_coords=True):
    """Grava um 'documento' no indice como o ParentDocumentRetriever grava."""
    for p in range(n_pais):
        pid = f"{nome}-pai-{p}"
        ds.mset([(pid, Document(page_content=f"texto do pai {p} de {nome}", metadata={"nome_arquivo": nome}))])
        vs.add_documents(
            [
                Document(
                    page_content=f"filho {p}.{c} de {nome}",
                    metadata={"nome_arquivo": nome, "doc_id": pid},
                )
                for c in range(filhos_por_pai)
            ],
            ids=[f"{pid}-filho-{c}" for c in range(filhos_por_pai)],
        )
    if com_coords:
        destino = coord_store._dir_arquivo(nome)
        os.makedirs(destino, exist_ok=True)
        with open(os.path.join(destino, "1.json"), "w", encoding="utf-8") as f:
            f.write("{}")


def _restos(vs, ds, nome):
    filhos = vs.get(where={"nome_arquivo": nome})["ids"]
    pais = [k for k in ds.yield_keys() if k.startswith(f"{nome}-")]
    coords = os.path.isdir(coord_store._dir_arquivo(nome))
    return filhos, pais, coords


# --------------------------------------------------------------------------
# purga do indice
# --------------------------------------------------------------------------

def test_purgar_apaga_filhos_pais_e_coordenadas_so_do_arquivo(stores):
    vs, ds = stores
    _indexar(vs, ds, "alvo.pdf")
    _indexar(vs, ds, "outro.pdf")

    rel = vector_ops.purgar_indice("alvo.pdf")

    assert rel == {"fatias": 6, "pais": 2}
    assert _restos(vs, ds, "alvo.pdf") == ([], [], False)
    # o vizinho fica intacto
    filhos, pais, coords = _restos(vs, ds, "outro.pdf")
    assert len(filhos) == 6 and len(pais) == 2 and coords


def test_purgar_acha_pai_orfao_sem_nenhum_filho(stores):
    """Indexacao interrompida entre os vetores e os pais (ou purga que falhou
    no meio) deixa pai sem filho; procurar so pelos filhos o esqueceria no
    disco e o BM25 seguiria devolvendo o texto dele."""
    vs, ds = stores
    ds.mset([("orfao-1", Document(page_content="texto orfao", metadata={"nome_arquivo": "alvo.pdf"}))])

    rel = vector_ops.purgar_indice("alvo.pdf")

    assert rel["pais"] == 1
    assert "orfao-1" not in list(ds.yield_keys())


def test_purgar_acha_filho_orfao_cujo_pai_ja_sumiu(stores):
    vs, ds = stores
    _indexar(vs, ds, "alvo.pdf", n_pais=1)
    ds.mdelete(["alvo.pdf-pai-0"])

    vector_ops.purgar_indice("alvo.pdf")

    assert vs.get(where={"nome_arquivo": "alvo.pdf"})["ids"] == []


def test_purgar_e_idempotente_e_nao_falha_em_arquivo_inexistente(stores):
    vs, ds = stores
    assert vector_ops.purgar_indice("nunca-existiu.pdf") == {"fatias": 0, "pais": 0}
    _indexar(vs, ds, "alvo.pdf")
    vector_ops.purgar_indice("alvo.pdf")
    assert vector_ops.purgar_indice("alvo.pdf") == {"fatias": 0, "pais": 0}


def test_purgar_propaga_erro_em_vez_de_engolir(stores, monkeypatch):
    """A versao antiga fazia print do erro e seguia: a purga 'terminava' com
    resto no indice. Agora quem chamou fica sabendo."""
    vs, ds = stores
    _indexar(vs, ds, "alvo.pdf")

    def quebra(**_):
        raise RuntimeError("chroma indisponivel")

    monkeypatch.setattr(vs, "delete", quebra)
    with pytest.raises(RuntimeError):
        vector_ops.purgar_indice("alvo.pdf")


# --------------------------------------------------------------------------
# remocao completa (inclui copias em disco)
# --------------------------------------------------------------------------

def test_remover_documento_apaga_copia_do_upload_e_planilha(stores, tmp_path):
    vs, ds = stores
    _indexar(vs, ds, "contrato.pdf")
    os.makedirs(settings.DATA_DIR, exist_ok=True)
    os.makedirs(settings.STRUCTURED_DATA_DIR, exist_ok=True)
    pdf = os.path.join(settings.DATA_DIR, "contrato.pdf")
    csv = os.path.join(settings.STRUCTURED_DATA_DIR, "contrato.pdf")
    outro = os.path.join(settings.DATA_DIR, "outro.pdf")
    for caminho in (pdf, csv, outro):
        open(caminho, "wb").write(b"x")

    rel = document_ops.remover_documento("contrato.pdf")

    assert rel["arquivo_original"] and rel["planilha"]
    assert not os.path.exists(pdf) and not os.path.exists(csv)
    assert os.path.exists(outro)
    assert _restos(vs, ds, "contrato.pdf") == ([], [], False)


def test_remover_planilha_csv_tira_ela_do_agente_pandas(stores):
    from data_processing.pandas_calc import get_all_dataframes, save_structured_file

    save_structured_file(b"a,b\n1,2\n", "dados.csv")
    assert len(get_all_dataframes()) == 1

    document_ops.remover_documento("dados.csv")

    assert get_all_dataframes() == []


@pytest.mark.parametrize("nome", ["../fora.txt", "..\\fora.txt", "sub/../../fora.txt"])
def test_remocao_nao_sai_do_diretorio_de_dados(stores, tmp_path, nome):
    fora = tmp_path / "fora.txt"
    fora.write_text("nao pode ser apagado")
    os.makedirs(settings.DATA_DIR, exist_ok=True)

    document_ops.remover_documento(nome)

    assert fora.exists()


# --------------------------------------------------------------------------
# cancelamento da indexacao
# --------------------------------------------------------------------------

class _AgenteFalso:
    """Indexa 'em lotes' como o PDFAgent, consultando `verificar` entre eles."""

    lotes = 5
    ao_terminar_lote = None  # callback(numero_do_lote) -- permite parar no meio

    def __init__(self, file):
        self.filename = file.filename
        os.makedirs(settings.DATA_DIR, exist_ok=True)
        with open(os.path.join(settings.DATA_DIR, file.filename), "wb") as f:
            f.write(b"%PDF fake")

    def process(self, verificar=None):
        verificar = verificar or (lambda: None)
        vs, ds = vector_ops.get_vector_store(), vector_ops._store
        for i in range(self.lotes):
            verificar()
            pid = f"{self.filename}-pai-{i}"
            ds.mset([(pid, Document(page_content=f"pai {i}", metadata={"nome_arquivo": self.filename}))])
            vs.add_documents(
                [Document(page_content=f"filho {i}", metadata={"nome_arquivo": self.filename, "doc_id": pid})],
                ids=[f"{pid}-f"],
            )
            if self.ao_terminar_lote:
                self.ao_terminar_lote(i)
        verificar()
        return {"status": "success", "message": "ok", "pages_processed": self.lotes}


class _Upload:
    def __init__(self, filename):
        self.filename = filename


def test_importacao_concluida_fica_no_indice_e_limpa_o_diario(stores):
    from api.routes import _indexar_arquivo

    vs, ds = stores
    res = _indexar_arquivo(_Upload("ok.pdf"), _AgenteFalso)

    assert res["status"] == "success"
    assert len(_restos(vs, ds, "ok.pdf")[0]) == 5
    assert ingest_control.pendencias_do_diario() == []


def test_cancelar_no_meio_nao_deixa_nenhum_resto(stores):
    from api.routes import _indexar_arquivo

    vs, ds = stores
    resultado = {}

    class Agente(_AgenteFalso):
        pass

    def parar_no_lote_2(i):
        if i == 1:  # ja entraram 2 lotes: o indice esta "pela metade"
            assert ingest_control.solicitar_cancelamento("meio.pdf")

    Agente.ao_terminar_lote = staticmethod(parar_no_lote_2)
    resultado = _indexar_arquivo(_Upload("meio.pdf"), Agente)

    assert resultado["status"] == "cancelled"
    assert _restos(vs, ds, "meio.pdf") == ([], [], False)
    assert not os.path.exists(os.path.join(settings.DATA_DIR, "meio.pdf"))
    assert ingest_control.pendencias_do_diario() == []
    assert "meio.pdf" not in ingest_control.nomes_em_indexacao()


def test_falha_no_meio_tambem_purga(stores):
    from api.routes import _indexar_arquivo

    vs, ds = stores

    class Quebra(_AgenteFalso):
        pass

    def explode(i):
        if i == 2:
            raise RuntimeError("ollama caiu")

    Quebra.ao_terminar_lote = staticmethod(explode)
    resultado = _indexar_arquivo(_Upload("falha.pdf"), Quebra)

    assert resultado["status"] == "error"
    assert "ollama caiu" in resultado["message"]
    assert _restos(vs, ds, "falha.pdf") == ([], [], False)
    assert not os.path.exists(os.path.join(settings.DATA_DIR, "falha.pdf"))


def test_status_error_do_parser_tambem_remove_a_copia_do_upload(stores):
    from api.routes import _indexar_arquivo

    class Vazio(_AgenteFalso):
        def process(self, verificar=None):
            return {"status": "error", "message": "nenhuma página legível", "pages_processed": 0}

    resultado = _indexar_arquivo(_Upload("vazio.pdf"), Vazio)

    assert resultado["status"] == "error"
    assert not os.path.exists(os.path.join(settings.DATA_DIR, "vazio.pdf"))


def test_mesmo_arquivo_nao_indexa_duas_vezes_ao_mesmo_tempo(stores):
    from api.routes import _indexar_arquivo

    segurou, soltar = threading.Event(), threading.Event()

    class Lento(_AgenteFalso):
        lotes = 1

        def process(self, verificar=None):
            segurou.set()
            soltar.wait(5)
            return super().process(verificar)

    primeiro = {}
    t = threading.Thread(target=lambda: primeiro.update(_indexar_arquivo(_Upload("dup.pdf"), Lento)))
    t.start()
    assert segurou.wait(5)

    segundo = _indexar_arquivo(_Upload("dup.pdf"), _AgenteFalso)
    soltar.set()
    t.join(10)

    assert segundo["status"] == "error" and "ja esta sendo" in segundo["message"]
    assert primeiro["status"] == "success"


def test_endpoint_delete_cancela_indexacao_em_curso_e_espera_parar(stores):
    """O caminho real do botao 'Cancelar': a indexacao roda numa thread, o DELETE
    chega no meio, pede a parada, espera ela terminar e so entao responde."""
    from api.routes import _indexar_arquivo

    vs, ds = stores
    chegou_no_lote_1, seguir = threading.Event(), threading.Event()

    class Parando(_AgenteFalso):
        lotes = 50

    def travar(i):
        if i == 1:
            chegou_no_lote_1.set()
            seguir.wait(5)

    Parando.ao_terminar_lote = staticmethod(travar)

    importacao = {}
    t = threading.Thread(target=lambda: importacao.update(_indexar_arquivo(_Upload("curso.pdf"), Parando)))
    t.start()
    assert chegou_no_lote_1.wait(5)
    assert ingest_control.em_indexacao("curso.pdf")

    # a indexacao esta no meio: o indice tem lotes dela
    assert _restos(vs, ds, "curso.pdf")[0]

    liberar = threading.Timer(0.3, seguir.set)  # DELETE ja pediu o cancelamento
    liberar.start()
    resposta = TestClient(app).delete("/api/documents", params={"filename": "curso.pdf"})
    t.join(10)

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["indexacao_cancelada"] is True
    assert importacao["status"] == "cancelled"
    assert _restos(vs, ds, "curso.pdf") == ([], [], False)
    assert not os.path.exists(os.path.join(settings.DATA_DIR, "curso.pdf"))


def test_endpoint_delete_de_documento_ja_indexado(stores):
    vs, ds = stores
    _indexar(vs, ds, "pronto.pdf")

    r = TestClient(app).delete("/api/documents", params={"filename": "pronto.pdf"})

    assert r.status_code == 200
    assert r.json()["fatias"] == 6 and r.json()["indexacao_cancelada"] is False
    assert _restos(vs, ds, "pronto.pdf") == ([], [], False)
    # remover de novo (repeticao apos falha de rede) continua sendo 200
    assert TestClient(app).delete("/api/documents", params={"filename": "pronto.pdf"}).status_code == 200


def test_endpoint_delete_exige_nome(stores):
    assert TestClient(app).delete("/api/documents", params={"filename": ""}).status_code == 422
    assert TestClient(app).delete("/api/documents").status_code == 422


def test_listagem_reflete_a_remocao(stores):
    vs, ds = stores
    _indexar(vs, ds, "a.pdf", n_pais=1)
    _indexar(vs, ds, "b.pdf", n_pais=1)
    cli = TestClient(app)
    assert cli.get("/api/documents").json()["indexados"] == ["a.pdf", "b.pdf"]
    cli.delete("/api/documents", params={"filename": "a.pdf"})
    assert cli.get("/api/documents").json()["indexados"] == ["b.pdf"]


# --------------------------------------------------------------------------
# arquivo em indexacao nao alimenta resposta
# --------------------------------------------------------------------------

def test_arquivo_em_indexacao_e_ocultado_da_recuperacao(stores, monkeypatch):
    # Recuperação de verdade (busca densa + BM25) sobre os stores temporários;
    # limiar de relevância desligado para o teste só medir a ocultação (a
    # coleção do teste é L2, não cosseno, então "1 - distância" sai negativo).
    vs, ds = stores
    _indexar(vs, ds, "pela-metade.pdf", n_pais=1)
    _indexar(vs, ds, "completo.pdf", n_pais=1)
    monkeypatch.setattr(settings, "RELEVANCE_MIN_SCORE", float("-inf"))
    vector_ops.invalidate_bm25_cache()

    with ingest_control.indexando("pela-metade.pdf"):
        durante = vector_ops.retrieve_relevant_documents("texto do pai")
    depois = vector_ops.retrieve_relevant_documents("texto do pai")
    vector_ops.invalidate_bm25_cache()

    assert [d.metadata["nome_arquivo"] for d in durante] == ["completo.pdf"]
    assert {d.metadata["nome_arquivo"] for d in depois} == {"pela-metade.pdf", "completo.pdf"}


def test_pagina_pedida_de_arquivo_em_indexacao_nao_e_devolvida(stores, monkeypatch):
    vs, ds = stores
    ds.mset([("p1", Document(page_content="x", metadata={"nome_arquivo": "meio.pdf", "paginas": "1,2"}))])

    with ingest_control.indexando("meio.pdf"):
        assert vector_ops.get_documents_by_page(1) == []
        assert vector_ops.detect_filename_mention("o que diz meio.pdf") is None
    assert len(vector_ops.get_documents_by_page(1)) == 1


# --------------------------------------------------------------------------
# diario: queda do processo no meio da indexacao
# --------------------------------------------------------------------------

def test_diario_sobrevive_a_queda_e_aponta_o_arquivo_a_purgar(stores):
    vs, ds = stores
    # simula o processo morrendo no meio: entra, grava lotes e NAO encerra limpo
    _indexar(vs, ds, "caiu.pdf")
    ingest_control._gravar_diario("caiu.pdf")

    assert ingest_control.pendencias_do_diario() == ["caiu.pdf"]

    # o que o lifespan faz na proxima subida
    for nome in ingest_control.pendencias_do_diario():
        document_ops.remover_documento(nome)
        ingest_control.limpar_diario(nome)

    assert _restos(vs, ds, "caiu.pdf") == ([], [], False)
    assert ingest_control.pendencias_do_diario() == []


def test_limpeza_que_falha_mantem_o_diario(stores, monkeypatch):
    """Se a purga pos-cancelamento falha, a marca fica -- senao ninguem mais
    saberia que existe resto desse arquivo no indice."""
    from api.routes import _indexar_arquivo

    def quebra(_nome):
        raise RuntimeError("disco cheio")

    monkeypatch.setattr("api.routes.remover_documento", quebra)

    class Cancela(_AgenteFalso):
        def process(self, verificar=None):
            raise IngestCancelled("x")

    resultado = _indexar_arquivo(_Upload("preso.pdf"), Cancela)

    assert resultado["status"] == "cancelled"
    assert "limpeza" in resultado["message"]
    assert ingest_control.pendencias_do_diario() == ["preso.pdf"]
