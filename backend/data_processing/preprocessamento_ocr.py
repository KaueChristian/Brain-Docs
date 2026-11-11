"""
Pré-processamento OpenCV das páginas que vão para o OCR (ING-2, Fase 2).

A Fase 2 do projeto previa binarização, remoção de ruído e correção de
inclinação antes do OCR; o `cv2` estava nas dependências e nunca foi
importado. Aqui os três passos existem, cada um ligado por configuração
(`OCR_DENOISE`, `OCR_DESKEW`, `OCR_BINARIZE`), e o padrão de cada um saiu de
medição com resultado conhecido (`tools/medir_preprocessamento_ocr.py`), não de
suposição: o docTR é uma rede treinada em imagem de documento comum, e
"limpar" a imagem pode tanto ajudar quanto atrapalhar.

O cuidado que não pode faltar: a correção de inclinação GIRA a imagem, e o
docTR devolve as caixas das palavras no enquadramento da imagem girada. Essas
caixas são as coordenadas do destaque visual (ING-9, Etapa 4), que é desenhado
sobre a página do PDF como ela é — torta. Por isso toda rotação aplicada
devolve a transformação inversa, e as caixas voltam ao enquadramento original
antes de serem gravadas (`Transformacao.para_original`).
"""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

from core.config import settings

# Inclinação abaixo disso não é corrigida: girar custa interpolação (borra a
# letra) e não ganha nada visível. 0,5° e não 0,3°: a capa digital do
# documento.pdf, com uma única linha de texto, "media" −0,30° — ruído da
# estimativa, não inclinação. Acima do máximo procurado, a página está de lado
# ou de cabeça para baixo — outro problema, que deskew não resolve.
INCLINACAO_MINIMA = 0.5
INCLINACAO_MAXIMA = 6.0
# Lado maior da imagem reduzida usada só para ESTIMAR o ângulo (rápido).
LADO_ESTIMATIVA = 1000


@dataclass
class Transformacao:
    """O que foi feito na imagem, e como levar uma caixa de volta ao enquadramento original."""
    largura: int
    altura: int
    passos: List[str] = field(default_factory=list)
    angulo: float = 0.0
    # Matriz afim 2x3 que leva um pixel da imagem PROCESSADA ao pixel original.
    inversa: Optional[np.ndarray] = None

    def para_original(self, x0: float, y0: float, x1: float, y1: float) -> Tuple[float, float, float, float]:
        """Caixa normalizada (0..1) na imagem processada -> caixa normalizada na página original."""
        if self.inversa is None:
            return x0, y0, x1, y1
        w, h = float(self.largura), float(self.altura)
        cantos = np.array([[x0 * w, y0 * h], [x1 * w, y0 * h], [x0 * w, y1 * h], [x1 * w, y1 * h]])
        pts = cantos @ self.inversa[:, :2].T + self.inversa[:, 2]
        xs, ys = np.clip(pts[:, 0] / w, 0.0, 1.0), np.clip(pts[:, 1] / h, 0.0, 1.0)
        return float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())


def _nitidez_das_linhas(binaria: np.ndarray, angulo: float) -> float:
    """
    Quão "listrado" fica o perfil horizontal da página girada de `angulo`.
    Com o texto alinhado, as linhas de texto e as entrelinhas viram faixas
    nítidas, e a diferença entre linhas vizinhas do perfil é máxima.
    """
    h, w = binaria.shape
    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angulo, 1.0)
    girada = cv2.warpAffine(binaria, m, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
    perfil = girada.sum(axis=1, dtype=np.float64)
    return float(np.sum(np.diff(perfil) ** 2))


def estimar_inclinacao(cinza: np.ndarray) -> float:
    """
    Ângulo (graus, convenção do `cv2.getRotationMatrix2D`) que endireita a página.

    Busca pelo perfil de projeção: procura, de grosso a fino, o ângulo em que o
    perfil das linhas fica mais nítido. Funciona em página de texto corrido,
    que é o caso do acervo (editais, contratos, normas digitalizados).
    """
    h, w = cinza.shape
    escala = min(1.0, LADO_ESTIMATIVA / float(max(h, w)))
    pequena = cv2.resize(cinza, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA) if escala < 1 else cinza
    _, binaria = cv2.threshold(pequena, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if not binaria.any():
        return 0.0

    def melhor(angulos):
        return max(angulos, key=lambda a: _nitidez_das_linhas(binaria, a))

    grosso = melhor(np.arange(-INCLINACAO_MAXIMA, INCLINACAO_MAXIMA + 1e-9, 0.5))
    fino = melhor(np.arange(grosso - 0.5, grosso + 0.5 + 1e-9, 0.1))
    return round(float(fino), 2)


def preprocessar_pagina(imagem: np.ndarray) -> Tuple[np.ndarray, Transformacao]:
    """
    Aplica à imagem (RGB, uint8, como sai do `DocumentFile.from_pdf`) os passos
    ligados na configuração e devolve a imagem pronta para o docTR e a
    transformação para levar as caixas de volta. Nenhum passo ligado: a imagem
    original, intacta.
    """
    if not (settings.OCR_DENOISE or settings.OCR_DESKEW or settings.OCR_BINARIZE):
        # Nada ligado: a imagem segue intacta, sem nem ser lida.
        return imagem, Transformacao(largura=0, altura=0)
    altura, largura = imagem.shape[:2]
    transf = Transformacao(largura=largura, altura=altura)

    # Só denoise e binarização exigem trabalhar em cinza. Com apenas o deskew
    # ligado, a imagem segue colorida e, sem inclinação a corrigir, INTACTA:
    # converter para cinza "à toa" já mudava o OCR (medido na capa do
    # documento.pdf: o ruído da arte saiu diferente).
    em_cinza = settings.OCR_DENOISE or settings.OCR_BINARIZE
    cinza = cv2.cvtColor(imagem, cv2.COLOR_RGB2GRAY) if imagem.ndim == 3 else imagem.copy()
    saida = imagem

    if settings.OCR_DENOISE:
        cinza = cv2.fastNlMeansDenoising(cinza, None, h=10, templateWindowSize=7, searchWindowSize=21)
        transf.passos.append("remoção de ruído")

    if settings.OCR_DESKEW:
        angulo = estimar_inclinacao(cinza)
        if INCLINACAO_MINIMA <= abs(angulo) < INCLINACAO_MAXIMA:
            m = cv2.getRotationMatrix2D((largura / 2.0, altura / 2.0), angulo, 1.0)
            if em_cinza:
                cinza = cv2.warpAffine(cinza, m, (largura, altura), flags=cv2.INTER_CUBIC,
                                       borderMode=cv2.BORDER_CONSTANT, borderValue=255)
            else:
                saida = cv2.warpAffine(imagem, m, (largura, altura), flags=cv2.INTER_CUBIC,
                                       borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))
            transf.angulo = angulo
            transf.inversa = cv2.invertAffineTransform(m)
            transf.passos.append(f"inclinação corrigida em {angulo:+.2f}°")

    if settings.OCR_BINARIZE:
        cinza = cv2.adaptiveThreshold(cinza, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
        transf.passos.append("binarização")

    return (cv2.cvtColor(cinza, cv2.COLOR_GRAY2RGB) if em_cinza else saida), transf
