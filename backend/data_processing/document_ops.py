"""
Remocao completa de um documento importado.

Um documento deixa rastro em quatro lugares do disco, e uma remocao que esquece
um deles faz o modelo "lembrar" de um arquivo que o usuario apagou:

1. Fatias filhas no Chroma             -> busca vetorial
2. Documentos-pai no `parent_store`    -> contexto entregue ao modelo e BM25
3. Caixas de palavras no `coords_store` -> destaque visual da citacao
4. A copia do upload em `DATA_DIR` (PDF/TXT) ou `STRUCTURED_DATA_DIR` (CSV/JSON)
   -> reindexacoes futuras e o agente Pandas, que le toda planilha da pasta

Os tres primeiros sao responsabilidade de `vector_ops.purgar_indice`; aqui ficam
o quarto e a composicao. Os caches em memoria (BM25) sao invalidados la dentro.
"""

import os
from typing import Optional

from core.config import settings
from data_processing.vector_ops import purgar_indice
from parsers.models.base_parser import nome_de_arquivo_seguro


def _localizar_copia(diretorio: str, nome: str) -> Optional[str]:
    """
    Caminho de `nome` dentro de `diretorio`, ou None se ele nao estiver la.

    O nome vem da tela, entao nunca vira caminho sem passar por
    `nome_de_arquivo_seguro` e pela checagem de contencao (mesmo cuidado do
    upload, que o ING-7 registra como risco de path traversal). E o unico
    ponto que transforma nome em caminho, tanto para apagar quanto para ler.
    """
    seguro = nome_de_arquivo_seguro(nome)
    base = os.path.realpath(diretorio)
    alvo = os.path.realpath(os.path.join(base, seguro))
    if os.path.dirname(alvo) != base or not os.path.isfile(alvo):
        return None
    return alvo


def _remover_copia(diretorio: str, nome: str) -> bool:
    """Apaga `nome` de `diretorio`, so se o caminho resolvido ficar dentro dele."""
    alvo = _localizar_copia(diretorio, nome)
    if alvo is None:
        return False
    os.remove(alvo)
    return True


def caminho_do_documento(nome: str) -> Optional[str]:
    """
    Onde esta a copia indexada de um documento (PDF/TXT), ou None.

    E o arquivo que o leitor de documentos mostra (Etapa 4): a copia que a
    ingestao leu, a mesma de onde sairam as coordenadas do destaque. Mostrar
    outro arquivo de mesmo nome poria o destaque sobre um texto que nao e o
    que o modelo leu.
    """
    return _localizar_copia(settings.DATA_DIR, nome)


def remover_copias_do_upload(nome: str) -> dict:
    return {
        "arquivo_original": _remover_copia(settings.DATA_DIR, nome),
        "planilha": _remover_copia(settings.STRUCTURED_DATA_DIR, nome),
    }


def remover_documento(nome: str, vectorstore: Optional[object] = None, docstore: Optional[object] = None) -> dict:
    """
    Apaga o documento de todos os lugares onde ele deixa rastro.

    Idempotente: chamar de novo sobre um documento ja removido (ou nunca
    indexado) devolve contadores zerados em vez de erro, para a remocao poder
    ser repetida sem medo depois de uma falha parcial.
    """
    relatorio = purgar_indice(nome, vectorstore=vectorstore, docstore=docstore)
    relatorio.update(remover_copias_do_upload(nome))
    return relatorio
