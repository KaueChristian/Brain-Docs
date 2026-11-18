# -*- coding: utf-8 -*-
"""Capa, folha de rosto e folha de aprovação (desenhadas direto no canvas, posições fixas)."""
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import simpleSplit
from reportlab.platypus import Paragraph

from abnt import H, LARG, M_ESQ, W

CX = M_ESQ + LARG / 2  # centro da mancha gráfica


def _central(c, linhas, y, fonte="TNR", tam=12, lead=15.0, caixa_alta=False):
    """Escreve linhas centralizadas, quebrando o que passar da mancha; devolve o y final."""
    c.setFont(fonte, tam)
    for txt in linhas:
        txt = txt.upper() if caixa_alta else txt
        for ln in simpleSplit(txt, fonte, tam, LARG):
            c.drawCentredString(CX, y, ln)
            y -= lead
    return y


def _natureza(c, meta, x, y_topo, extra=None):
    """Natureza do trabalho: espaço simples, alinhada do meio da mancha para a margem direita."""
    st = ParagraphStyle("nat", fontName="TNR", fontSize=12, leading=14.4, alignment=TA_JUSTIFY)
    txt = (f"Trabalho de Conclusão de Curso apresentado ao curso de {meta['curso']} do "
           f"{meta.get('instituicao_nat', meta['instituicao'])}, "
           f"como requisito parcial para a obtenção do título de {meta['grau']}.")
    p = Paragraph(txt, st)
    w, h = p.wrap(LARG / 2, 400)
    p.drawOn(c, x, y_topo - h)
    y = y_topo - h
    if extra:
        p2 = Paragraph(extra, st)
        w2, h2 = p2.wrap(LARG / 2, 200)
        y -= 14.4
        p2.drawOn(c, x, y - h2)
        y -= h2
    return y


def capa(meta):
    def f(c, doc):
        c.saveState()
        y = H - 3 * cm
        y = _central(c, [meta["instituicao"]], y, caixa_alta=True)
        y = _central(c, [meta["curso"]], y - 2, tam=12)
        y = H - 8.5 * cm
        for a in meta["autores"]:
            y = _central(c, [a], y, caixa_alta=True)
        # título e subtítulo no meio da página
        y = H / 2 + 1.8 * cm
        y = _central(c, [meta["titulo"]], y, fonte="TNR-B", tam=16, lead=20, caixa_alta=True)
        y = _central(c, [meta["subtitulo"]], y - 6, tam=12, lead=15)
        _central(c, [meta["cidade"]], 2 * cm + 16)
        _central(c, [meta["ano"]], 2 * cm)
        c.restoreState()
    return f


def rosto(meta):
    def f(c, doc):
        c.saveState()
        y = H - 3 * cm
        for a in meta["autores"]:
            y = _central(c, [a], y, caixa_alta=True)
        y = H / 2 + 3.2 * cm
        y = _central(c, [meta["titulo"]], y, fonte="TNR-B", tam=14, lead=18, caixa_alta=True)
        y = _central(c, [meta["subtitulo"]], y - 6)
        _natureza(c, meta, M_ESQ + LARG / 2, H / 2 - 1.2 * cm, extra=f"Orientador(a): {meta['orientador']}")
        _central(c, [meta["cidade"]], 2 * cm + 16)
        _central(c, [meta["ano"]], 2 * cm)
        c.restoreState()
    return f


def aprovacao(meta):
    def f(c, doc):
        c.saveState()
        y = H - 3 * cm
        for a in meta["autores"]:
            y = _central(c, [a], y, caixa_alta=True)
        y = H - 7.0 * cm
        y = _central(c, [meta["titulo"]], y, fonte="TNR-B", tam=13, lead=16, caixa_alta=True)
        y = _central(c, [meta["subtitulo"]], y - 6)
        y = _natureza(c, meta, M_ESQ + LARG / 2, y - 22)
        y -= 26
        c.setFont("TNR", 12)
        c.drawString(M_ESQ, y, "Aprovado em: ____ de ________________ de ________.")
        y -= 34
        _central(c, ["BANCA EXAMINADORA"], y, fonte="TNR-B")
        y -= 40
        membros = [(meta["orientador"], "Orientador(a)")] + [(b, "Membro da banca") for b in meta["banca"]]
        for nome, papel in membros:
            c.setLineWidth(0.6)
            c.line(M_ESQ + 2.5 * cm, y, M_ESQ + LARG - 2.5 * cm, y)
            y -= 14
            y = _central(c, [nome] if nome else [""], y, lead=14)
            y = _central(c, [f"{papel} · {meta.get('instituicao_curta', meta['instituicao'])}"], y, tam=11, lead=14)
            y -= 26
        c.restoreState()
    return f
