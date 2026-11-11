import os
import re
import shutil
import tempfile
import unicodedata
from abc import ABC, abstractmethod

from fastapi import UploadFile

from core.config import settings


def nome_de_arquivo_seguro(filename: str) -> str:
    """
    Reduz o nome vindo do upload a um nome de arquivo simples.

    O nome e escolhido por quem envia, entao nunca pode virar caminho: descarta
    diretorios, neutraliza ".." e corta separadores. Sem isso, um upload
    chamado "../../backend/main.py" escreveria fora de DATA_DIR.
    """
    base = os.path.basename(filename or "").replace("\\", "/").split("/")[-1]
    base = unicodedata.normalize("NFKC", base).strip().strip(".")
    base = re.sub(r'[\x00-\x1f<>:"|?*]', "_", base)
    return base or "arquivo_sem_nome"


def _mesmo_conteudo(a: str, b: str) -> bool:
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            bloco_a, bloco_b = fa.read(65536), fb.read(65536)
            if bloco_a != bloco_b:
                return False
            if not bloco_a:
                return True


def salvar_upload(file: UploadFile) -> str:
    """
    Grava o upload em DATA_DIR sem destruir o arquivo de destino.

    A gravacao vai para um temporario no mesmo diretorio e so entao substitui o
    destino. O motivo e concreto: a versao anterior abria o destino direto em
    modo "wb" e copiava do stream de origem. Quando os dois eram o MESMO
    arquivo -- que e o caso de qualquer rotina que reprocesse o que ja esta em
    DATA_DIR -- o `open(..., "wb")` truncava o arquivo antes da primeira
    leitura, e o documento original era perdido. Foi assim que tres PDFs do
    acervo foram zerados. Escrevendo em temporario, o pior caso e sobrar um
    temporario; o original so e trocado depois que a copia esta completa.
    """
    nome = nome_de_arquivo_seguro(file.filename)
    destino = os.path.join(settings.DATA_DIR, nome)
    os.makedirs(settings.DATA_DIR, exist_ok=True)

    fd, temporario = tempfile.mkstemp(dir=settings.DATA_DIR, prefix=".upload-")
    try:
        with os.fdopen(fd, "wb") as buffer:
            file.file.seek(0)
            shutil.copyfileobj(file.file, buffer)
        try:
            os.replace(temporario, destino)
        except PermissionError:
            # No Windows, `os.replace` falha se o destino estiver aberto -- o
            # que acontece justamente quando se reprocessa um arquivo lido de
            # DATA_DIR. Se o que iamos gravar e byte a byte o que ja esta la,
            # nao ha nada a fazer e o upload pode ser dado por concluido.
            # Conteudo diferente e falha de verdade e sobe.
            if not (os.path.exists(destino) and _mesmo_conteudo(temporario, destino)):
                raise
            os.remove(temporario)
    except BaseException:
        if os.path.exists(temporario):
            os.remove(temporario)
        raise
    finally:
        file.file.seek(0)

    return destino


class BaseParser(ABC):
    def __init__(self, file: UploadFile):
        super().__init__()
        self.saved_path = salvar_upload(file)

    def __repr__(self):
        return "Agent"

    @abstractmethod
    def process(self, verificar=None): ...
