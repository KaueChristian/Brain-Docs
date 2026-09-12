"""
Reindexacao completa do acervo (Etapa 1).

A Etapa 1 muda o que vai para o indice (tamanho e fronteira do chunk, prefixo
do embedding, metadados) E como o indice compara vetores (`hnsw:space`). O
`hnsw:space` so e gravado na CRIACAO da colecao -- o Chroma ignora o parametro
numa colecao existente --, entao trocar a configuracao sem recriar a colecao
deixaria o indice em L2 dando a impressao de estar em cosseno. Por isso a
reindexacao apaga a colecao antes.

Faca backup antes (docs/VALIDATION_PROTOCOL.md, passo 3):
    cp -r data/chromadb_store data/chromadb_store.bak-AAAAMMDD

Uso:
    python -m tools.reindex --dry-run     # so lista o que seria indexado
    python -m tools.reindex --limpar      # apaga indice e reindexa tudo
"""

import argparse
import io
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import settings

EXTENSOES = {".pdf", ".txt"}


class _Upload:
    """
    Adapta um arquivo do disco a interface que os agentes esperam.

    O conteudo e carregado para a MEMORIA antes de ser entregue ao agente, e
    isso nao e detalhe de performance. O `BaseParser.__init__` copia todo
    upload para `settings.DATA_DIR` usando o nome do arquivo como destino:

        dest_path = os.path.join(settings.DATA_DIR, file.filename)
        with open(dest_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    Reindexar le justamente de DATA_DIR, entao origem e destino sao o MESMO
    arquivo. Passar um handle aberto sobre ele faz o `open(..., "wb")` truncar
    o arquivo para zero antes que o `copyfileobj` tenha lido qualquer byte --
    e o PDF original e destruido. Aconteceu: tres PDFs do acervo foram zerados
    assim antes deste comentario existir. Com os bytes em memoria, o truncamento
    do destino nao afeta a fonte.
    """

    def __init__(self, caminho):
        self.filename = os.path.basename(caminho)
        with open(caminho, "rb") as origem:
            self.file = io.BytesIO(origem.read())

    def close(self):
        self.file.close()


def listar_arquivos(somente: list = None) -> list:
    raiz = settings.DATA_DIR
    if not os.path.isdir(raiz):
        return []
    achados = []
    for nome in sorted(os.listdir(raiz)):
        if os.path.splitext(nome)[1].lower() not in EXTENSOES:
            continue
        if somente and nome not in somente:
            continue
        achados.append(os.path.join(raiz, nome))
    return achados


def limpar_indice():
    for caminho in (settings.CHROMA_PERSIST_DIR, settings.PARENT_STORE_DIR, settings.COORD_STORE_DIR):
        if os.path.isdir(caminho):
            shutil.rmtree(caminho, ignore_errors=True)
            print(f"  removido: {caminho}")
        os.makedirs(caminho, exist_ok=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limpar", action="store_true", help="apaga o índice antes de reindexar")
    ap.add_argument("--dry-run", action="store_true", help="apenas lista os arquivos")
    ap.add_argument(
        "arquivos", nargs="*",
        help="nomes específicos a indexar; sem isso, indexa tudo em DATA_DIR",
    )
    args = ap.parse_args()

    arquivos = listar_arquivos(args.arquivos)
    print(f"Arquivos encontrados em {settings.DATA_DIR}: {len(arquivos)}")
    for a in arquivos:
        print(f"  - {os.path.basename(a)}  ({os.path.getsize(a) / 1024:.0f} KB)")

    if args.dry_run:
        return

    if args.limpar:
        print("\nLimpando índice existente...")
        limpar_indice()

    # Importados so agora: instanciar o vetor store antes da limpeza recriaria
    # a colecao com a metrica antiga.
    from parsers.pdf_parser import PDFAgent
    from parsers.txt_parser import TXTAgent
    from data_processing.vector_ops import invalidate_bm25_cache

    print("\nReindexando...")
    total_paginas = total_pais = total_coords = total_ocr = 0

    for caminho in arquivos:
        nome = os.path.basename(caminho)
        ext = os.path.splitext(nome)[1].lower()
        upload = _Upload(caminho)
        inicio = time.time()
        try:
            agente = PDFAgent(upload) if ext == ".pdf" else TXTAgent(upload)
            resultado = agente.process()
        except Exception as e:
            print(f"  [ERRO] {nome}: {type(e).__name__}: {e}")
            continue
        finally:
            upload.close()

        if resultado.get("status") != "success":
            print(f"  [FALHA] {nome}: {resultado.get('message')}")
            continue

        paginas = resultado.get("pages_processed", 0)
        pais = resultado.get("parent_documents", 0)
        coords = resultado.get("pages_with_coordinates", 0)
        ocr = resultado.get("pages_ocr", 0)
        total_paginas += paginas
        total_pais += pais
        total_coords += coords
        total_ocr += ocr

        print(
            f"  [OK] {nome}: {paginas} páginas ({ocr} via OCR) -> {pais} documentos-pai, "
            f"{coords} páginas com coordenadas [{time.time() - inicio:.1f}s]"
        )

    invalidate_bm25_cache()

    print(
        f"\nTotal: {total_paginas} páginas ({total_ocr} via OCR), {total_pais} documentos-pai, "
        f"{total_coords} páginas com coordenadas."
    )
    print("Confira as métricas com: python -m tools.index_metrics")


if __name__ == "__main__":
    main()
