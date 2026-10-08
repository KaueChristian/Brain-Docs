"""
Controle das indexacoes em curso: cancelamento, exclusao mutua e diario.

Por que existe: a indexacao e uma requisicao longa (segundos a minutos, com
OCR) e antes nao havia como interrompe-la nem como remover o documento depois.
Pior: uma falha ou queda no meio deixava fatias de um documento pela metade no
indice, e a busca passava a responder com base num arquivo incompleto.

Tres garantias, cada uma com seu mecanismo:

1. Cancelamento cooperativo. `solicitar_cancelamento` levanta um evento que o
   pipeline consulta entre paginas e entre lotes (`ControleIndexacao.verificar`).
   Nao se mata a thread: uma chamada ao Chroma/Ollama interrompida no meio e
   exatamente o que corrompe o indice.
2. Exclusao mutua por arquivo. Reindexar o mesmo nome enquanto ele esta sendo
   removido (ou o contrario) misturaria versoes. Cada nome tem uma trava.
3. Diario. A marca gravada no inicio so e apagada quando o indice do arquivo
   esta consistente. Se o processo morrer no meio, a marca sobrevive e
   `pendencias_do_diario` diz o que purgar na proxima subida.
"""

import hashlib
import json
import os
import threading
import time
from contextlib import contextmanager
from typing import Dict, Iterator, List

from core.config import settings


class IngestCancelled(Exception):
    """A indexacao foi cancelada a pedido do usuario."""


class IngestEmAndamento(Exception):
    """O arquivo ja esta sendo indexado (ou removido) por outra requisicao."""


class _Entrada:
    def __init__(self) -> None:
        self.trava = threading.Lock()
        self.cancelar = threading.Event()


_mutex = threading.Lock()
_entradas: Dict[str, _Entrada] = {}


def _entrada(nome: str) -> _Entrada:
    with _mutex:
        return _entradas.setdefault(nome, _Entrada())


def _marca(nome: str) -> str:
    digest = hashlib.sha1(nome.encode("utf-8")).hexdigest()
    return os.path.join(settings.INGEST_JOURNAL_DIR, f"{digest}.json")


def _gravar_diario(nome: str) -> None:
    os.makedirs(settings.INGEST_JOURNAL_DIR, exist_ok=True)
    with open(_marca(nome), "w", encoding="utf-8") as f:
        json.dump({"arquivo": nome, "inicio": time.time()}, f, ensure_ascii=False)


def limpar_diario(nome: str) -> None:
    try:
        os.remove(_marca(nome))
    except FileNotFoundError:
        pass


def pendencias_do_diario() -> List[str]:
    """Arquivos cuja indexacao nao terminou de forma limpa (queda do processo)."""
    if not os.path.isdir(settings.INGEST_JOURNAL_DIR):
        return []
    nomes: List[str] = []
    for item in os.listdir(settings.INGEST_JOURNAL_DIR):
        if not item.endswith(".json"):
            continue
        try:
            with open(os.path.join(settings.INGEST_JOURNAL_DIR, item), "r", encoding="utf-8") as f:
                nome = json.load(f).get("arquivo")
        except (OSError, ValueError):
            continue
        if nome:
            nomes.append(nome)
    return nomes


class ControleIndexacao:
    """Entregue ao pipeline: `verificar()` levanta `IngestCancelled` se for o caso."""

    def __init__(self, nome: str, entrada: _Entrada) -> None:
        self.nome = nome
        self._entrada = entrada

    def verificar(self) -> None:
        if self._entrada.cancelar.is_set():
            raise IngestCancelled(self.nome)

    @property
    def cancelado(self) -> bool:
        return self._entrada.cancelar.is_set()

    def encerrar_limpo(self) -> None:
        """
        Declara o indice do arquivo consistente (indexado por inteiro ou
        totalmente purgado). Sem esta chamada a marca do diario permanece.
        """
        limpar_diario(self.nome)


@contextmanager
def indexando(nome: str) -> Iterator[ControleIndexacao]:
    """Reserva o arquivo para indexacao; levanta `IngestEmAndamento` se ocupado."""
    entrada = _entrada(nome)
    if not entrada.trava.acquire(blocking=False):
        raise IngestEmAndamento(nome)
    try:
        entrada.cancelar.clear()
        _gravar_diario(nome)
        yield ControleIndexacao(nome, entrada)
    finally:
        entrada.trava.release()


@contextmanager
def exclusivo(nome: str, timeout: float) -> Iterator[None]:
    """
    Espera qualquer indexacao do arquivo terminar e segura a trava enquanto a
    remocao acontece, para um novo upload do mesmo nome nao correr junto.
    Levanta `TimeoutError` se a indexacao cancelada nao parar a tempo.
    """
    entrada = _entrada(nome)
    if not entrada.trava.acquire(timeout=timeout):
        raise TimeoutError(nome)
    try:
        yield
    finally:
        entrada.trava.release()


def em_indexacao(nome: str) -> bool:
    return _entrada(nome).trava.locked()


def solicitar_cancelamento(nome: str) -> bool:
    """Pede a parada da indexacao de `nome`. False se nao havia nenhuma."""
    entrada = _entrada(nome)
    if entrada.trava.locked():
        entrada.cancelar.set()
        return True
    return False


def nomes_em_indexacao() -> set:
    """
    Arquivos que ainda nao terminaram de indexar. Seus trechos existem no indice
    (os lotes entram um a um), mas NAO podem alimentar uma resposta: um arquivo
    pela metade e pior que um arquivo ausente, porque o modelo responde com
    seguranca sobre um documento que so conhece em parte.
    """
    with _mutex:
        return {nome for nome, e in _entradas.items() if e.trava.locked()}
