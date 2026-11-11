"""
ING-2: pré-processamento OpenCV antes do OCR.

O que precisa valer:
- a inclinação estimada é a da página (medida contra uma rotação conhecida);
- a caixa que o docTR devolve na imagem endireitada volta ao enquadramento da
  página ORIGINAL — é onde a Etapa 4 desenha o destaque;
- com tudo desligado, a imagem chega intacta ao OCR (nenhum efeito colateral).

A medida de acerto do OCR com o docTR de verdade está em
`tools/medir_preprocessamento_ocr.py` (lenta demais para a suíte).
"""
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from core.config import settings
from data_processing.ocr_pipeline import _palavras_ocr
from data_processing.preprocessamento_ocr import estimar_inclinacao, preprocessar_pagina


def _pagina_de_texto(largura=900, altura=1200):
    """Página branca com 'linhas de texto' (faixas de palavras pretas)."""
    img = np.full((altura, largura, 3), 255, np.uint8)
    rng = np.random.default_rng(7)
    for y in range(120, altura - 120, 36):
        x = 90
        while x < largura - 140:
            w = int(rng.integers(30, 90))
            cv2.rectangle(img, (x, y), (x + w, y + 14), (0, 0, 0), -1)
            x += w + 14
    return img


def _girar(img, angulo):
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angulo, 1.0)
    return cv2.warpAffine(img, m, (w, h), borderValue=(255, 255, 255)), m


@pytest.fixture
def so_deskew(monkeypatch):
    monkeypatch.setattr(settings, "OCR_DESKEW", True)
    monkeypatch.setattr(settings, "OCR_DENOISE", False)
    monkeypatch.setattr(settings, "OCR_BINARIZE", False)


@pytest.mark.parametrize("inclinacao", [-3.5, -1.2, 2.5])
def test_estima_a_inclinacao_de_uma_pagina_girada(inclinacao):
    torta, _ = _girar(_pagina_de_texto(), inclinacao)
    cinza = cv2.cvtColor(torta, cv2.COLOR_RGB2GRAY)
    assert estimar_inclinacao(cinza) == pytest.approx(-inclinacao, abs=0.15)


def test_pagina_reta_segue_intacta(so_deskew):
    # sem inclinação a corrigir, nem a conversão para cinza acontece (ela sozinha
    # já mudava o OCR da capa do documento.pdf)
    img = _pagina_de_texto()
    saida, transf = preprocessar_pagina(img)
    assert saida is img
    assert transf.angulo == 0.0 and transf.inversa is None and transf.passos == []


def test_so_deskew_gira_a_imagem_colorida(so_deskew):
    img = _pagina_de_texto()
    img[:, :, 0] = np.where(img[:, :, 0] == 0, 200, img[:, :, 0])  # texto avermelhado: imagem colorida
    torta, _ = _girar(img, 2.0)
    saida, transf = preprocessar_pagina(torta)
    assert transf.inversa is not None
    assert not np.array_equal(saida[:, :, 0], saida[:, :, 1])  # continua colorida


def test_caixa_na_imagem_endireitada_volta_ao_lugar_na_pagina_original(so_deskew):
    original = _pagina_de_texto()
    torta, m_torta = _girar(original, 3.0)
    h, w = torta.shape[:2]
    reta, transf = preprocessar_pagina(torta)
    assert transf.angulo == pytest.approx(-3.0, abs=0.15)

    # uma "palavra" da página original: onde ela está na página torta (a que o
    # usuário vê no PDF) e onde ela está na imagem endireitada (a que o docTR lê)
    cx, cy = 300.0, 500.0
    na_torta = m_torta @ np.array([cx, cy, 1.0])
    m_reta = cv2.invertAffineTransform(transf.inversa)
    na_reta = m_reta @ np.array([na_torta[0], na_torta[1], 1.0])
    meia = 4.0
    x0, y0, x1, y1 = transf.para_original(
        (na_reta[0] - meia) / w, (na_reta[1] - meia) / h, (na_reta[0] + meia) / w, (na_reta[1] + meia) / h)
    centro = ((x0 + x1) / 2 * w, (y0 + y1) / 2 * h)
    assert centro == pytest.approx((na_torta[0], na_torta[1]), abs=1.0)


def test_palavras_do_ocr_sao_levadas_ao_enquadramento_original(so_deskew):
    torta, _ = _girar(_pagina_de_texto(), 2.0)
    _, transf = preprocessar_pagina(torta)
    palavra = SimpleNamespace(value="Art. 14", geometry=((0.40, 0.40), (0.50, 0.42)))
    pagina = SimpleNamespace(blocks=[SimpleNamespace(lines=[SimpleNamespace(words=[palavra])])])
    sem, com = _palavras_ocr(pagina)[0], _palavras_ocr(pagina, transf)[0]
    assert (sem.x0, sem.y0) == (0.40, 0.40)
    assert (com.x0, com.y0) != (0.40, 0.40)  # foi levada de volta
    assert 0.0 <= com.x0 < com.x1 <= 1.0 and 0.0 <= com.y0 < com.y1 <= 1.0


def test_tudo_desligado_entrega_a_imagem_intacta(monkeypatch):
    for chave in ("OCR_DESKEW", "OCR_DENOISE", "OCR_BINARIZE"):
        monkeypatch.setattr(settings, chave, False)
    img = _pagina_de_texto()
    saida, transf = preprocessar_pagina(img)
    assert saida is img and transf.passos == [] and transf.inversa is None


def test_binarizacao_e_denoise_quando_ligados(monkeypatch):
    monkeypatch.setattr(settings, "OCR_DESKEW", False)
    monkeypatch.setattr(settings, "OCR_DENOISE", True)
    monkeypatch.setattr(settings, "OCR_BINARIZE", True)
    ruidosa = np.clip(_pagina_de_texto().astype(int) + np.random.default_rng(1).normal(0, 25, (1200, 900, 3)), 0, 255)
    saida, transf = preprocessar_pagina(ruidosa.astype(np.uint8))
    assert transf.passos == ["remoção de ruído", "binarização"]
    assert set(np.unique(saida)) <= {0, 255} and saida.shape == (1200, 900, 3)
