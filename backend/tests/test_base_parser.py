"""
Regressao da gravacao de upload.

A versao anterior do `BaseParser` abria o destino em "wb" e copiava do stream
de origem. Quando origem e destino eram o mesmo arquivo -- qualquer rotina que
reprocesse o que ja esta em DATA_DIR --, o destino era truncado antes da
primeira leitura e o documento original se perdia. Foram tres PDFs do acervo
zerados assim; `GOVERNANÇA.pdf` e o termo de compromisso nao tinham copia em
lugar nenhum e nao voltaram.
"""

import io
import os
from unittest.mock import MagicMock, patch

import pytest

from parsers.models.base_parser import nome_de_arquivo_seguro, salvar_upload


def fake_upload(filename, conteudo):
    up = MagicMock()
    up.filename = filename
    up.file = io.BytesIO(conteudo)
    return up


def test_reprocessar_arquivo_ja_existente_nao_destroi_o_original(tmp_path):
    destino = tmp_path / "documento.pdf"
    conteudo = b"%PDF-1.4 conteudo original que nao pode sumir"
    destino.write_bytes(conteudo)

    with patch("parsers.models.base_parser.settings") as s:
        s.DATA_DIR = str(tmp_path)
        # Exatamente o cenario destrutivo: o stream do "upload" e um handle
        # aberto sobre o proprio arquivo de destino.
        with open(destino, "rb") as handle:
            up = MagicMock()
            up.filename = "documento.pdf"
            up.file = handle
            salvar_upload(up)

    print(f"\n  [ENTRADA] upload cujo stream aponta para o próprio destino")
    print(f"  [SAÍDA]   {destino.stat().st_size} bytes (original tinha {len(conteudo)})")

    assert destino.read_bytes() == conteudo, "o arquivo de origem foi destruído"


def test_upload_normal_grava_o_conteudo(tmp_path):
    with patch("parsers.models.base_parser.settings") as s:
        s.DATA_DIR = str(tmp_path)
        caminho = salvar_upload(fake_upload("novo.pdf", b"%PDF-1.4 novo"))

    print(f"\n  [SAÍDA] gravado em {os.path.basename(caminho)}")
    assert open(caminho, "rb").read() == b"%PDF-1.4 novo"


def test_nao_deixa_temporario_para_tras(tmp_path):
    with patch("parsers.models.base_parser.settings") as s:
        s.DATA_DIR = str(tmp_path)
        salvar_upload(fake_upload("a.pdf", b"conteudo"))

    restos = [f for f in os.listdir(tmp_path) if f.startswith(".upload-")]
    print(f"\n  [SAÍDA] temporários remanescentes: {restos}")
    assert restos == []


@pytest.mark.parametrize(
    "entrada,esperado",
    [
        ("../../backend/main.py", "main.py"),
        ("..\\..\\evil.pdf", "evil.pdf"),
        ("/etc/passwd", "passwd"),
        ("..", "arquivo_sem_nome"),
        ("normal.pdf", "normal.pdf"),
    ],
)
def test_nome_de_arquivo_nunca_vira_caminho(entrada, esperado):
    obtido = nome_de_arquivo_seguro(entrada)
    print(f"\n  {entrada!r} -> {obtido!r}")
    assert obtido == esperado
    assert os.sep not in obtido and "/" not in obtido


def test_upload_com_path_traversal_grava_dentro_de_data_dir(tmp_path):
    destino_dir = tmp_path / "data"
    destino_dir.mkdir()
    fora = tmp_path / "roubado.pdf"

    with patch("parsers.models.base_parser.settings") as s:
        s.DATA_DIR = str(destino_dir)
        caminho = salvar_upload(fake_upload("../roubado.pdf", b"payload"))

    print(f"\n  [ENTRADA] upload chamado '../roubado.pdf'")
    print(f"  [SAÍDA]   gravado em {caminho}")

    assert os.path.dirname(os.path.abspath(caminho)) == str(destino_dir)
    assert not fora.exists()
