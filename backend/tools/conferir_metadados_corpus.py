"""
Confere os metadados que o extrator tira dos PDFs do corpus sintetico contra o
GABARITO declarado de antemao em `tools/gerar_corpus_validacao.py` (ING-4 e
vigencia, diferencial #2). Nao usa Ollama nem indice: le o PDF, extrai o texto
como a ingestao faz (pdfplumber) e roda `extrair_metadados_documento`.

Uso (a partir de backend/):
    python -m tools.conferir_metadados_corpus ../data/corpus_validacao
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pdfplumber

from data_processing.metadata_extractor import extrair_metadados_documento
from tools.gerar_corpus_validacao import GABARITO


def main() -> int:
    pasta = sys.argv[1] if len(sys.argv) > 1 else "../data/corpus_validacao"
    certos = total = 0
    for nome, esperado in GABARITO.items():
        caminho = os.path.join(pasta, nome)
        with pdfplumber.open(caminho) as pdf:
            texto = "\n\n".join((p.extract_text() or "").strip() for p in pdf.pages)
        meta = extrair_metadados_documento(texto, nome)
        print(f"\n{nome}")
        for campo, valor in esperado.items():
            total += 1
            obtido = meta.get(campo)
            ok = obtido == valor
            certos += ok
            print(f"  {'OK ' if ok else 'ERR'} {campo:<18} esperado={valor!r:<34} obtido={obtido!r}")
    print(f"\n{certos}/{total} campos corretos")
    return 0 if certos == total else 1


if __name__ == "__main__":
    sys.exit(main())
