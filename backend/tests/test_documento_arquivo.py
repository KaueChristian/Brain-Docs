"""
Leitor de documentos (Etapa 4): a rota que entrega o PDF indexado a tela.

A propriedade que importa e dupla. A rota tem de devolver EXATAMENTE a copia
que a ingestao leu (e sobre ela que o destaque e desenhado), e nao pode
devolver nada que esteja fora da pasta do acervo: o nome vem da tela e a API
nao tem autenticacao (GOV-2 removido), entao um nome que virasse caminho
abriria qualquer arquivo do disco.
"""
import io
import os

import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient

from core.config import settings
from data_processing import document_ops
from main import app
from parsers.models.base_parser import salvar_upload

# A rota nao interpreta o arquivo: so os bytes importam.
PDF = b"%PDF-1.4\n%conteudo de teste do acervo\n"
ROTA = "/api/documents/file"


@pytest.fixture
def acervo():
    """`DATA_DIR` ja aponta para um diretorio temporario (`conftest.py`)."""
    os.makedirs(settings.DATA_DIR, exist_ok=True)
    return settings.DATA_DIR


def _gravar(pasta, nome, conteudo=PDF):
    caminho = os.path.join(pasta, nome)
    with open(caminho, "wb") as f:
        f.write(conteudo)
    return caminho


def _abrir(nome, **kwargs):
    return TestClient(app).get(ROTA, params={"filename": nome}, **kwargs)


def test_entrega_o_pdf_indexado_byte_a_byte(acervo):
    _gravar(acervo, "CONTRATO_045_2024.pdf")

    r = _abrir("CONTRATO_045_2024.pdf")

    assert r.status_code == 200
    assert r.content == PDF
    assert r.headers["content-type"] == "application/pdf"
    # Reimportar o mesmo nome substitui a copia: o leitor nao pode mostrar a antiga.
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["content-disposition"].startswith("inline")


def test_acha_pelo_nome_do_indice_a_copia_que_o_upload_gravou(acervo):
    """
    O indice guarda o nome ORIGINAL do upload; a copia em disco e gravada com o
    nome normalizado (`nome_de_arquivo_seguro`: "nº" vira "no"). A tela so
    conhece o nome do indice, e e por ele que o leitor tem de achar a copia.
    """
    nome = "Relatório de auditoria - nº 1.pdf"
    gravado = salvar_upload(UploadFile(file=io.BytesIO(PDF + b"acentuado"), filename=nome))
    assert os.path.basename(gravado) != nome  # o upload de fato normalizou

    r = _abrir(nome)

    assert r.status_code == 200
    assert r.content == PDF + b"acentuado"


def test_documento_que_nao_esta_no_acervo_e_404(acervo):
    r = _abrir("nunca-importado.pdf")

    assert r.status_code == 404
    assert "nunca-importado.pdf" in r.json()["detail"]


@pytest.mark.parametrize(
    "nome",
    [
        "../canario.pdf",
        "..\\canario.pdf",
        "../../canario.pdf",
        "subpasta/../../canario.pdf",
        "{ABSOLUTO}",
    ],
)
def test_nao_entrega_arquivo_fora_da_pasta_do_acervo(acervo, tmp_path, nome):
    """O canario existe e e um PDF valido, um nivel acima da pasta do acervo."""
    canario = _gravar(str(tmp_path), "canario.pdf", b"%PDF-1.4\nSEGREDO\n")
    assert os.path.dirname(canario) != os.path.realpath(acervo)

    r = _abrir(nome.replace("{ABSOLUTO}", canario))

    assert r.status_code == 404
    assert b"SEGREDO" not in r.content


def test_nome_de_outro_arquivo_do_acervo_nao_vaza_pelo_caminho(acervo):
    """Diretorio dentro do acervo nao e documento: so arquivo direto da pasta."""
    os.makedirs(os.path.join(acervo, "pasta.pdf"))

    assert _abrir("pasta.pdf").status_code == 404


def test_so_pdf_e_aberto_no_leitor(acervo):
    _gravar(acervo, "notas.txt", b"texto do acervo")

    r = _abrir("notas.txt")

    assert r.status_code == 415
    assert b"texto do acervo" not in r.content


def test_nome_vazio_e_recusado(acervo):
    assert _abrir("").status_code == 422
    assert TestClient(app).get(ROTA).status_code == 422


def test_pedido_parcial_devolve_so_o_intervalo(acervo):
    """O pdf.js pode pedir o arquivo em intervalos (`Range`)."""
    _gravar(acervo, "longo.pdf")

    r = _abrir("longo.pdf", headers={"Range": "bytes=0-3"})

    assert r.status_code == 206
    assert r.content == b"%PDF"


def test_documento_removido_deixa_de_ser_entregue(acervo):
    _gravar(acervo, "removido.pdf")
    assert _abrir("removido.pdf").status_code == 200

    document_ops.remover_copias_do_upload("removido.pdf")

    assert _abrir("removido.pdf").status_code == 404
