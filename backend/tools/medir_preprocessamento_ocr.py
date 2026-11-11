"""
Mede o pré-processamento OpenCV do OCR (ING-2) com resultado CONHECIDO.

Não há PDF escaneado com gabarito no acervo, então o escaneamento é simulado a
partir de páginas de texto nativo, onde a verdade é exata:

1. a página é renderizada como o docTR a renderiza (`DocumentFile.from_pdf`,
   escala 2) e o texto e a caixa de cada palavra vêm do `pdfplumber`;
2. a imagem é degradada como um escaneamento ruim — inclinação, ruído,
   desfoque, compressão JPEG — com parâmetros fixos (semente fixa);
3. para cada combinação de passos (`OCR_DENOISE`, `OCR_DESKEW`, `OCR_BINARIZE`)
   a página passa pelo `preprocessar_pagina` e pelo docTR de verdade.

Duas medidas por combinação:
  - acerto de palavras: fração das palavras verdadeiras que o OCR devolveu,
    em ordem (sem acento, caixa e pontuação);
  - erro de posição: distância entre o centro da caixa que o pipeline grava
    (já levada de volta ao enquadramento original, se houve deskew) e o centro
    verdadeiro da mesma palavra NA PÁGINA ESCANEADA (a caixa do pdfplumber
    girada pela inclinação simulada), em % da largura da página. É o que o
    destaque da Etapa 4 vai desenhar: precisa cair em cima da palavra.

Uso, a partir de backend/ (leva alguns minutos: o docTR roda na CPU):
    python -m tools.medir_preprocessamento_ocr
    python -m tools.medir_preprocessamento_ocr --json saida.json
"""

import argparse
import io
import json
import os
import re
import statistics
import sys
import time
import unicodedata
from difflib import SequenceMatcher

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

RAIZ = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..")
PAGINAS = [
    ("data/corpus_validacao/CONTRATO_045_2024.pdf", 1),
    ("data/corpus_validacao/CONTRATO_045_2024.pdf", 2),
    ("data/corpus_validacao/EDITAL_PREGAO_12_2024.pdf", 1),
    ("data/corpus_validacao/EDITAL_PREGAO_12_2024.pdf", 3),
    ("data/corpus_validacao/RESOLUCAO_CFC_1203_2009.pdf", 1),
    ("data/raw_pdfs/documento.pdf", 20),
    ("data/raw_pdfs/documento.pdf", 50),
]
DEGRADACOES = {
    "leve": dict(angulo=1.2, ruido=12, desfoque=0, jpeg=80),
    "forte": dict(angulo=3.5, ruido=30, desfoque=3, jpeg=35),
}
COMBINACOES = {
    "nenhum": (False, False, False),
    "denoise": (True, False, False),
    "deskew": (False, True, False),
    "denoise+deskew": (True, True, False),
    "deskew+binarizacao": (False, True, True),
    "denoise+deskew+binarizacao": (True, True, True),
}


def _norm(t):
    t = unicodedata.normalize("NFKD", t).encode("ASCII", "ignore").decode("ASCII").lower()
    return re.sub(r"[^a-z0-9]+", "", t)


def _verdade(caminho, numero):
    """Palavras (normalizadas) e caixas 0..1 da página, pelo pdfplumber."""
    import pdfplumber
    with pdfplumber.open(caminho) as pdf:
        pag = pdf.pages[numero - 1]
        w, h = float(pag.width), float(pag.height)
        palavras = []
        for p in pag.extract_words():
            n = _norm(p["text"])
            if n:
                palavras.append((n, (p["x0"] / w, p["top"] / h, p["x1"] / w, p["bottom"] / h)))
        return palavras


def _degradar(img, angulo, ruido, desfoque, jpeg, semente):
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angulo, 1.0)
    out = cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    rng = np.random.default_rng(semente)
    out = np.clip(out.astype(np.float32) + rng.normal(0, ruido, out.shape), 0, 255).astype(np.uint8)
    if desfoque:
        out = cv2.GaussianBlur(out, (desfoque, desfoque), 0)
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, jpeg])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR), m


def _centro_escaneado(caixa, m, w, h):
    """Centro verdadeiro da palavra na página escaneada (girada por `m`)."""
    cx, cy = (caixa[0] + caixa[2]) / 2 * w, (caixa[1] + caixa[3]) / 2 * h
    x, y = m @ np.array([cx, cy, 1.0])
    return x / w, y / h


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", help="grava os resultados brutos neste arquivo")
    args = ap.parse_args()

    from doctr.io import DocumentFile
    from core.config import settings
    from data_processing.ocr_pipeline import _palavras_ocr, get_ocr_predictor
    from data_processing.preprocessamento_ocr import preprocessar_pagina

    predictor = get_ocr_predictor()
    resultados = []
    for caminho, numero in PAGINAS:
        caminho_abs = os.path.join(RAIZ, caminho)
        verdade = _verdade(caminho_abs, numero)
        imagem = DocumentFile.from_pdf(caminho_abs)[numero - 1]
        h, w = imagem.shape[:2]
        for nome_deg, deg in DEGRADACOES.items():
            escaneada, m = _degradar(imagem, semente=numero, **deg)
            for nome_comb, (dn, dk, bn) in COMBINACOES.items():
                settings.OCR_DENOISE, settings.OCR_DESKEW, settings.OCR_BINARIZE = dn, dk, bn
                t0 = time.perf_counter()
                pronta, transf = preprocessar_pagina(escaneada)
                t_prep = time.perf_counter() - t0
                pagina = predictor([pronta]).pages[0]
                t_total = time.perf_counter() - t0
                palavras = _palavras_ocr(pagina, transf)

                lidas = [(_norm(p.texto), p) for p in palavras if _norm(p.texto)]
                sm = SequenceMatcher(None, [v[0] for v in verdade], [l[0] for l in lidas], autojunk=False)
                casadas, erros = 0, []
                for bloco in sm.get_matching_blocks():
                    for k in range(bloco.size):
                        casadas += 1
                        _, caixa_v = verdade[bloco.a + k]
                        p = lidas[bloco.b + k][1]
                        ex, ey = _centro_escaneado(caixa_v, m, w, h)
                        erros.append(float(np.hypot((p.x0 + p.x1) / 2 - ex, (p.y0 + p.y1) / 2 - ey)))
                registro = {
                    "pagina": f"{os.path.basename(caminho)} p.{numero}", "degradacao": nome_deg,
                    "combinacao": nome_comb, "acerto_palavras": round(casadas / max(1, len(verdade)), 4),
                    "erro_posicao_mediano_pct": round(100 * statistics.median(erros), 3) if erros else None,
                    "erro_posicao_p90_pct": round(100 * float(np.percentile(erros, 90)), 3) if erros else None,
                    "angulo_corrigido": transf.angulo, "tempo_prep_s": round(t_prep, 2),
                    "tempo_total_s": round(t_total, 2),
                }
                resultados.append(registro)
                print(f"{registro['pagina']:<34} {nome_deg:<5} {nome_comb:<27} acerto={registro['acerto_palavras']:.3f} "
                      f"pos={registro['erro_posicao_mediano_pct']}% p90={registro['erro_posicao_p90_pct']}% "
                      f"ang={transf.angulo:+.2f} t={registro['tempo_total_s']}s", flush=True)

    print("\n=== médias por degradação e combinação ===")
    for nome_deg in DEGRADACOES:
        for nome_comb in COMBINACOES:
            rs = [r for r in resultados if r["degradacao"] == nome_deg and r["combinacao"] == nome_comb]
            print(f"{nome_deg:<5} {nome_comb:<27} acerto={statistics.mean(r['acerto_palavras'] for r in rs):.3f} "
                  f"pos_mediano={statistics.mean(r['erro_posicao_mediano_pct'] for r in rs if r['erro_posicao_mediano_pct'] is not None):.3f}% "
                  f"tempo={statistics.mean(r['tempo_total_s'] for r in rs):.1f}s")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(resultados, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
