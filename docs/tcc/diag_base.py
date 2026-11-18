# -*- coding: utf-8 -*-
"""Primitivas de desenho (caixas, setas, cilindros, losangos, atores UML) sobre o canvas do ReportLab."""
import math

from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.utils import simpleSplit

VERDE = HexColor("#2f6a5a")
VERDE_C = HexColor("#e2eee8")
CINZA = HexColor("#5c5c5c")
CINZA_C = HexColor("#f1f1f1")
CINZA_M = HexColor("#c9c9c9")
AMBAR = HexColor("#b4601a")
AMBAR_C = HexColor("#fbeedd")
VERMELHO = HexColor("#9b2c2c")
AZUL = HexColor("#2c4f7c")
AZUL_C = HexColor("#e3ebf5")


def _linhas(texto, titulo, fonte_t, fonte, size, largura):
    out = []
    if titulo:
        for par in titulo.split("\n"):
            out += [(l, fonte_t) for l in (simpleSplit(par, fonte_t, size, largura) or [""])]
    if texto:
        for par in texto.split("\n"):
            out += [(l, fonte) for l in (simpleSplit(par, fonte, size, largura) or [""])]
    return out


def texto_em(c, x, y, w, h, texto="", titulo="", size=8.3, cor=black, align="c", pad=4, lead=None, valign="m",
             bold=False):
    fonte = "Sans-B" if bold else "Sans"
    linhas = _linhas(texto, titulo, "Sans-B", fonte, size, w - 2 * pad)
    lead = lead or size * 1.2
    total = len(linhas) * lead
    if valign == "m":
        y0 = y + h / 2 + total / 2 - size * 0.82
    elif valign == "t":
        y0 = y + h - pad - size * 0.82
    else:
        y0 = y + pad + total - size * 0.82
    c.setFillColor(cor)
    for i, (ln, fn) in enumerate(linhas):
        c.setFont(fn, size)
        yy = y0 - i * lead
        if align == "c":
            c.drawCentredString(x + w / 2, yy, ln)
        elif align == "r":
            c.drawRightString(x + w - pad, yy, ln)
        else:
            c.drawString(x + pad, yy, ln)
    return total


def caixa(c, x, y, w, h, texto="", titulo="", fill=white, stroke=black, size=8.3, r=3, lw=0.8, dash=None,
          cor=black, align="c", pad=4, valign="m", lead=None, bold=False):
    c.saveState()
    c.setLineWidth(lw)
    if dash:
        c.setDash(*dash)
    c.setFillColor(fill)
    c.setStrokeColor(stroke)
    c.roundRect(x, y, w, h, r, stroke=1, fill=1)
    c.restoreState()
    texto_em(c, x, y, w, h, texto, titulo, size, cor, align, pad, lead, valign, bold)


def rotulo(c, x, y, texto, size=7.6, align="c", bold=False, cor=CINZA, italico=False):
    fonte = "Sans-BI" if (bold and italico) else "Sans-B" if bold else "Sans-I" if italico else "Sans"
    c.setFont(fonte, size)
    c.setFillColor(cor)
    if align == "c":
        c.drawCentredString(x, y, texto)
    elif align == "r":
        c.drawRightString(x, y, texto)
    else:
        c.drawString(x, y, texto)


def rotulo_h(c, x, y, texto, size=7.2, align="c", cor=CINZA):
    """Rótulo com fundo branco (não se perde sob linhas)."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    wt = stringWidth(texto, "Sans", size)
    x0 = x - wt / 2 if align == "c" else (x - wt if align == "r" else x)
    c.saveState()
    c.setFillColor(white)
    c.rect(x0 - 1.5, y - 1.8, wt + 3, size + 1.6, stroke=0, fill=1)
    c.restoreState()
    rotulo(c, x, y, texto, size, align, cor=cor)


def _ponta(c, x1, y1, x2, y2, tam=5.2, cor=black, aberta=False):
    ang = math.atan2(y2 - y1, x2 - x1)
    a1 = ang + math.radians(155)
    a2 = ang - math.radians(155)
    p = c.beginPath()
    p.moveTo(x2, y2)
    p.lineTo(x2 + tam * math.cos(a1), y2 + tam * math.sin(a1))
    if aberta:
        p.moveTo(x2, y2)
    p.lineTo(x2 + tam * math.cos(a2), y2 + tam * math.sin(a2))
    c.saveState()
    c.setFillColor(cor)
    c.setStrokeColor(cor)
    c.setDash()
    if aberta:
        c.setLineWidth(0.8)
        c.drawPath(p, stroke=1, fill=0)
    else:
        p.close()
        c.drawPath(p, stroke=1, fill=1)
    c.restoreState()


def seta(c, x1, y1, x2, y2, rot=None, dash=None, lw=0.9, cor=black, dupla=False, aberta=False, rot_pos=0.5,
         rot_dx=0, rot_dy=3, rot_size=7.2, rot_align="c"):
    c.saveState()
    c.setStrokeColor(cor)
    c.setLineWidth(lw)
    if dash:
        c.setDash(*dash)
    c.line(x1, y1, x2, y2)
    c.restoreState()
    _ponta(c, x1, y1, x2, y2, cor=cor, aberta=aberta)
    if dupla:
        _ponta(c, x2, y2, x1, y1, cor=cor, aberta=aberta)
    if rot:
        rotulo_h(c, x1 + (x2 - x1) * rot_pos + rot_dx, y1 + (y2 - y1) * rot_pos + rot_dy, rot, rot_size, rot_align)


def poli(c, pts, dash=None, lw=0.9, cor=black, seta_fim=True, aberta=False):
    c.saveState()
    c.setStrokeColor(cor)
    c.setLineWidth(lw)
    if dash:
        c.setDash(*dash)
    p = c.beginPath()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    c.drawPath(p, stroke=1, fill=0)
    c.restoreState()
    if seta_fim:
        _ponta(c, pts[-2][0], pts[-2][1], pts[-1][0], pts[-1][1], cor=cor, aberta=aberta)


def losango(c, cx, cy, w, h, texto="", fill=white, stroke=black, size=7.8, lw=0.8):
    c.saveState()
    c.setLineWidth(lw)
    c.setFillColor(fill)
    c.setStrokeColor(stroke)
    p = c.beginPath()
    p.moveTo(cx - w / 2, cy)
    p.lineTo(cx, cy + h / 2)
    p.lineTo(cx + w / 2, cy)
    p.lineTo(cx, cy - h / 2)
    p.close()
    c.drawPath(p, stroke=1, fill=1)
    c.restoreState()
    texto_em(c, cx - w / 2 + 8, cy - h / 2, w - 16, h, texto, size=size)


def cilindro(c, x, y, w, h, texto="", titulo="", fill=CINZA_C, stroke=black, size=7.8, lw=0.8):
    e = min(7, h / 4)
    c.saveState()
    c.setLineWidth(lw)
    c.setFillColor(fill)
    c.setStrokeColor(stroke)
    c.rect(x, y + e / 2, w, h - e, stroke=0, fill=1)
    c.ellipse(x, y, x + w, y + e, stroke=1, fill=1)
    c.setStrokeColor(fill)
    c.rect(x + 0.4, y + e / 2 + 0.2, w - 0.8, h - e - 0.4, stroke=0, fill=1)
    c.setStrokeColor(stroke)
    c.line(x, y + e / 2, x, y + h - e / 2)
    c.line(x + w, y + e / 2, x + w, y + h - e / 2)
    c.ellipse(x, y + h - e, x + w, y + h, stroke=1, fill=1)
    c.restoreState()
    texto_em(c, x, y, w, h - e, texto, titulo, size)


def terminal(c, x, y, w, h, texto, fill=VERDE_C, stroke=VERDE, size=8.0):
    caixa(c, x, y, w, h, texto, fill=fill, stroke=stroke, r=h / 2, size=size)


def ator(c, cx, y, nome, size=8):
    """Boneco palito UML com o nome abaixo."""
    c.saveState()
    c.setStrokeColor(black)
    c.setLineWidth(1)
    c.setFillColor(white)
    c.circle(cx, y + 36, 5.5, stroke=1, fill=1)
    c.line(cx, y + 30.5, cx, y + 14)
    c.line(cx - 10, y + 25, cx + 10, y + 25)
    c.line(cx, y + 14, cx - 8, y + 2)
    c.line(cx, y + 14, cx + 8, y + 2)
    c.restoreState()
    for i, ln in enumerate(simpleSplit(nome, "Sans-B", size, 70) or [nome]):
        rotulo(c, cx, y - 8 - i * (size + 1), ln, size, bold=True, cor=black)


def elipse(c, cx, cy, w, h, texto="", fill=white, stroke=black, size=7.8, lw=0.8):
    c.saveState()
    c.setLineWidth(lw)
    c.setFillColor(fill)
    c.setStrokeColor(stroke)
    c.ellipse(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, stroke=1, fill=1)
    c.restoreState()
    texto_em(c, cx - w / 2 + 6, cy - h / 2, w - 12, h, texto, size=size)


def nota(c, x, y, w, h, texto, size=7.4, fill=HexColor("#fff9e0")):
    c.saveState()
    c.setFillColor(fill)
    c.setStrokeColor(CINZA)
    c.setLineWidth(0.7)
    d = 7
    p = c.beginPath()
    p.moveTo(x, y)
    p.lineTo(x + w, y)
    p.lineTo(x + w, y + h - d)
    p.lineTo(x + w - d, y + h)
    p.lineTo(x, y + h)
    p.close()
    c.drawPath(p, stroke=1, fill=1)
    c.line(x + w - d, y + h, x + w - d, y + h - d)
    c.line(x + w - d, y + h - d, x + w, y + h - d)
    c.restoreState()
    texto_em(c, x, y, w - 4, h, texto, size=size, align="l", pad=5)


def moldura(c, x, y, w, h, titulo="", dash=(3, 2), stroke=CINZA, size=8, fill=None):
    c.saveState()
    c.setStrokeColor(stroke)
    c.setLineWidth(0.9)
    if dash:
        c.setDash(*dash)
    if fill is not None:
        c.setFillColor(fill)
    c.roundRect(x, y, w, h, 5, stroke=1, fill=1 if fill is not None else 0)
    c.restoreState()
    if titulo:
        rotulo(c, x + 7, y + h - 11, titulo, size, align="l", bold=True, cor=stroke)
