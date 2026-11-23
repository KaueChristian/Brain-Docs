# -*- coding: utf-8 -*-
"""Gráficos de medição (dados registrados em PROJECT_CONTEXT.md) e o cronograma do projeto."""
from datetime import date

from reportlab.pdfbase.pdfmetrics import stringWidth

from diag_base import *  # noqa: F401,F403

SERIE = [HexColor("#8a8a8a"), HexColor("#9fc3b6"), HexColor("#d9a860"), VERDE]


def _eixo_y(c, x0, y0, x1, y1, vmax, passo, fmt=lambda v: f"{v:g}", grade=True):
    n = int(round(vmax / passo))
    for i in range(n + 1):
        v = i * passo
        y = y0 + (y1 - y0) * v / vmax
        c.saveState()
        c.setStrokeColor(CINZA_M if i else black)
        c.setLineWidth(0.4 if i else 0.8)
        if grade:
            c.line(x0, y, x1, y)
        c.restoreState()
        rotulo(c, x0 - 4, y - 2.4, fmt(v), 6.6, align="r", cor=black)
    c.saveState()
    c.setLineWidth(0.8)
    c.line(x0, y0, x0, y1)
    c.restoreState()


def _barra(c, x, y0, w, h, cor):
    c.saveState()
    c.setFillColor(cor)
    c.setStrokeColor(black)
    c.setLineWidth(0.4)
    c.rect(x, y0, w, max(h, 0.3), stroke=1, fill=1)
    c.restoreState()


def _legenda(c, itens, x, y, w):
    xx = x
    for nome, cor in itens:
        caixa(c, xx, y, 9, 9, fill=cor, r=1, lw=0.4)
        rotulo(c, xx + 13, y + 1.5, nome, 6.9, align="l", cor=black)
        xx += 13 + stringWidth(nome, "Sans", 6.9) + 14


# ------------------------------------------------------------------ gráfico 1: modelos
H_GMOD = 262


def g_modelos(c, w, h):
    x0, x1, y0, y1 = 38, w - 8, 44, h - 46
    _eixo_y(c, x0, y0, x1, y1, 100, 20, lambda v: f"{v:g}%")
    modelos = ["llama3.1:8b", "qwen2.5:7b (inicial)", "gemma3:4b", "qwen2.5:7b (final)"]
    _legenda(c, list(zip(modelos, SERIE)), 38, h - 20, w)
    grupos = [
        ("Acertos no gabarito\n(de 39 respostas)", [(27, 39), (36, 39), (30, 39), (39, 39)]),
        ("Parecer com as 4 seções\n(de 39 respostas)", [(30, 39), (36, 39), (6, 39), (39, 39)]),
        ("Abstenção correta fora\ndo escopo (de 9)", [(9, 9), (9, 9), (6, 9), (9, 9)]),
    ]
    gw = (x1 - x0) / len(grupos)
    bw = (gw - 30) / 4
    for gi, (nome, vals) in enumerate(grupos):
        gx = x0 + gi * gw + 15
        for i, (a, b) in enumerate(vals):
            pct = 100.0 * a / b
            hh = (y1 - y0) * pct / 100
            _barra(c, gx + i * bw, y0, bw - 3, hh, SERIE[i])
            rotulo(c, gx + i * bw + (bw - 3) / 2, y0 + hh + 3, f"{a}/{b}", 6.8, bold=True, cor=black)
        for k, ln in enumerate(nome.split("\n")):
            rotulo(c, x0 + gi * gw + gw / 2, y0 - 12 - k * 8.5, ln, 7.2, cor=black)


# ------------------------------------------------------------------ gráfico 2: índice
H_GIND = 214


def g_indice(c, w, h):
    paineis = [
        ("Mediana de tokens\npor documento-pai", 217, 1505, 2000, "{:,.0f}", True),
        ("Fragmentos degenerados\n(% dos pais)", 14.1, 0.0, 16, "{:.1f}%", False),
        ("Documentos com lixo\ntipográfico (% > 2%)", 13.8, 0.0, 16, "{:.1f}%", False),
        ("Páginas com coordenadas\ncapturadas (%)", 0.0, 100.0, 100, "{:.0f}%", False),
    ]
    pw = (w - 10) / 4
    for i, (tit, a, d, vmax, fm, faixa) in enumerate(paineis):
        px = 6 + i * pw
        x0, x1 = px + 22, px + pw - 8
        y0, y1 = 40, h - 52
        # eixo simples
        c.saveState()
        c.setLineWidth(0.8)
        c.line(x0, y0, x1, y0)
        c.line(x0, y0, x0, y1)
        c.restoreState()
        if faixa:
            ya, yb = y0 + (y1 - y0) * 1500 / vmax, y1
            c.saveState()
            c.setFillColor(VERDE_C)
            c.setStrokeColor(VERDE)
            c.setDash(2, 2)
            c.setLineWidth(0.5)
            c.rect(x0, ya, x1 - x0, yb - ya, stroke=1, fill=1)
            c.restoreState()
            rotulo(c, x0 + 3, y1 - 8, "faixa-alvo", 5.8, align="l", cor=VERDE)
            rotulo(c, x0 + 3, y1 - 15, "1.500–2.000", 5.8, align="l", cor=VERDE)
        bw = (x1 - x0 - 12) / 2
        for j, (v, cor, nm) in enumerate(((a, SERIE[0], "antes"), (d, VERDE, "depois"))):
            hh = (y1 - y0) * v / vmax
            bx = x0 + 4 + j * (bw + 4)
            _barra(c, bx, y0, bw, hh, cor)
            rotulo(c, bx + bw / 2, y0 + hh + 3, fm.format(v).replace(",", "."), 7.0, bold=True, cor=black)
            rotulo(c, bx + bw / 2, y0 - 9, nm, 6.8, cor=black)
        for k, ln in enumerate(tit.split("\n")):
            rotulo(c, px + pw / 2, h - 14 - k * 8.6, ln, 7.2, bold=(k == 0), cor=black)


# ------------------------------------------------------------------ gráfico 3: relevância
H_GREL = 298


def g_relevancia(c, w, h):
    xa, xb = 150, w - 14
    vmin, vmax = 0.60, 1.20

    def X(v):
        return xa + (xb - xa) * (v - vmin) / (vmax - vmin)

    def faixa(y, v0, v1, cor, aberto_esq=False, aberto_dir=False, rot=""):
        n = 14
        altura = 15
        # parte sólida
        c.saveState()
        c.setFillColor(cor)
        c.setStrokeColor(black)
        c.setLineWidth(0.4)
        c.rect(X(v0), y, X(v1) - X(v0), altura, stroke=1, fill=1)
        c.restoreState()
        # extremidade aberta: degradê
        if aberto_dir or aberto_esq:
            c.saveState()
            c.setFillColor(cor)
            for k in range(n):
                c.setFillAlpha(0.55 * (1 - k / n))
                if aberto_dir:
                    c.rect(X(v1) + k * 2.2, y, 2.2, altura, stroke=0, fill=1)
                else:
                    c.rect(X(v0) - (k + 1) * 2.2, y, 2.2, altura, stroke=0, fill=1)
            c.restoreState()
        if rot:
            rotulo(c, (X(v0) + X(v1)) / 2, y + 4.2, rot, 7.0, bold=True, cor=black)

    def eixo(ytopo, ybase, titulo):
        rotulo(c, 6, ytopo + 12, titulo, 7.8, align="l", bold=True, cor=black)
        c.saveState()
        c.setLineWidth(0.8)
        c.line(xa, ybase, xb, ybase)
        c.restoreState()
        for i in range(7):
            v = 0.6 + i * 0.1
            c.saveState()
            c.setStrokeColor(CINZA_M)
            c.setLineWidth(0.4)
            c.line(X(v), ybase, X(v), ytopo)
            c.restoreState()
            rotulo(c, X(v), ybase - 9, f"{v:.1f}".replace(".", ","), 6.6, cor=black)

    # painel A: só cosseno
    ytA, ybA = h - 26, h - 102
    eixo(ytA, ybA, "A) Só o cosseno (versão anterior): as faixas se sobrepõem")
    rotulo(c, 6, ybA + 52, "Fora do acervo (8 perguntas)", 7.0, align="l", cor=black)
    faixa(ybA + 46, 0.60, 0.753, AMBAR_C, aberto_esq=True, rot="até 0,753")
    rotulo(c, 6, ybA + 24, "Pai que contém o fato (10)", 7.0, align="l", cor=black)
    faixa(ybA + 18, 0.713, 1.20, VERDE_C, aberto_dir=True, rot="a partir de 0,713")
    c.saveState()
    c.setFillColor(VERMELHO)
    c.setFillAlpha(0.14)
    c.rect(X(0.713), ybA, X(0.753) - X(0.713), ytA - ybA, stroke=0, fill=1)
    c.restoreState()
    rotulo(c, X(0.733), ytA - 8, "sobreposição", 6.4, cor=VERMELHO, bold=True)
    # painel B: cosseno + lexical
    ytB, ybB = h - 156, 26
    eixo(ytB, ybB, "B) Relevância do pai = cosseno + 0,3 × cobertura lexical (usada no sistema)")
    rotulo(c, 6, ybB + 82, "Fora do acervo (8)", 7.0, align="l", cor=black)
    faixa(ybB + 76, 0.60, 0.848, AMBAR_C, aberto_esq=True, rot="máx. 0,848")
    rotulo(c, 6, ybB + 56, "Legítimas sem gabarito (6)", 7.0, align="l", cor=black)
    faixa(ybB + 50, 0.897, 1.20, VERDE_C, aberto_dir=True, rot="mín. 0,897")
    rotulo(c, 6, ybB + 30, "Gabarito (10 perguntas)", 7.0, align="l", cor=black)
    faixa(ybB + 24, 1.007, 1.124, VERDE, rot="1,007–1,124")
    # limiar
    c.saveState()
    c.setStrokeColor(VERMELHO)
    c.setLineWidth(1.2)
    c.setDash(4, 2)
    c.line(X(0.87), ybB - 2, X(0.87), ytB + 2)
    c.restoreState()
    rotulo(c, X(0.87), ybB - 20, "limiar 0,87", 7.0, bold=True, cor=VERMELHO)


# ------------------------------------------------------------------ gráfico 4: OCR
H_GOCR = 232


def g_ocr(c, w, h):
    x0, x1, y0, y1 = 38, w - 8, 52, h - 40
    _eixo_y(c, x0, y0, x1, y1, 100, 20, lambda v: f"{v:g}%")
    _legenda(c, [("escaneamento leve (1,2°, ruído, JPEG 80)", SERIE[1]), ("escaneamento forte (3,5°, ruído, desfoque, JPEG 35)", SERIE[3])], 38, h - 20, w)
    combos = [("nenhum\n(como era)", 97.2, 55.8), ("deskew\n(adotado)", 98.5, 98.2), ("denoise\n+ deskew", 98.5, 98.2), ("deskew +\nbinarização", 97.5, 96.1)]
    gw = (x1 - x0) / len(combos)
    bw = (gw - 26) / 2
    for i, (nm, leve, forte) in enumerate(combos):
        gx = x0 + i * gw + 13
        for j, (v, cor) in enumerate(((leve, SERIE[1]), (forte, SERIE[3]))):
            hh = (y1 - y0) * v / 100
            _barra(c, gx + j * bw, y0, bw - 2, hh, cor)
            rotulo(c, gx + j * bw + (bw - 2) / 2, y0 + hh + 3, f"{v:.1f}".replace(".", ","), 6.8, bold=True, cor=black)
        for k, ln in enumerate(nm.split("\n")):
            rotulo(c, x0 + i * gw + gw / 2, y0 - 12 - k * 8.5, ln, 7.2, cor=black)
    rotulo(c, (x0 + x1) / 2, 4, "acerto de palavras, medido contra o texto nativo do mesmo PDF (7 páginas)", 6.6, cor=CINZA)


# ------------------------------------------------------------------ gráfico 5: suíte de testes
H_GTES = 232


def g_testes(c, w, h):
    x0, x1, y0, y1 = 34, w - 8, 52, h - 34
    _eixo_y(c, x0, y0, x1, y1, 440, 80, lambda v: f"{v:g}")
    dados = [("11/09", 41, 2), ("17/09", 48, 2), ("02/10", 51, 2), ("08/10", 74, 2), ("13/10", 102, 2),
             ("04/11", 107, 2), ("10/11", 170, 0), ("11/11\n(etapa 4)", 187, 0), ("11/11\n(REC-9)", 209, 0),
             ("17/11\n(vig.)", 285, 0), ("18/11\n(#5)", 310, 0), ("22/11\n(#1,4,5)", 387, 0), ("22/11\n(etapa 7)", 421, 0),
             ("22/11\n(config.)", 427, 0)]
    gw = (x1 - x0) / len(dados)
    bw = gw - 8
    for i, (dt, ok, falha) in enumerate(dados):
        bx = x0 + i * gw + 4
        h_ok = (y1 - y0) * ok / 440
        h_f = (y1 - y0) * falha / 440
        _barra(c, bx, y0, bw, h_ok, VERDE)
        if falha:
            _barra(c, bx, y0 + h_ok, bw, max(h_f, 2.2), VERMELHO)
        rotulo(c, bx + bw / 2, y0 + h_ok + max(h_f, 2.2 if falha else 0) + 3, f"{ok}" + (f" + {falha}" if falha else ""), 6.8, bold=True, cor=black)
        for k, ln in enumerate(dt.split("\n")):
            rotulo(c, bx + bw / 2, y0 - 11 - k * 8.5, ln, 7.0, cor=black)
    _legenda(c, [("testes aprovados", VERDE), ("testes com falha (as 2 falhas antigas de mock desatualizado)", VERMELHO)], 34, h - 18, w)
    rotulo(c, (x0 + x1) / 2, 6, "pytest completo, rodado ao fim de cada etapa (datas de 2026)", 6.6, cor=CINZA)


# ------------------------------------------------------------------ linha do tempo / fases
H_TEMPO = 347


def linha_do_tempo(c, w, h):
    d0 = date(2026, 3, 1)
    d1 = date(2026, 11, 30)
    total = (d1 - d0).days
    xa, xb = 196, w - 8

    def X(d):
        return xa + (xb - xa) * (d - d0).days / total

    fases = [
        ("Protótipo: PDR, ChromaDB, embeddings locais", date(2026, 3, 5), date(2026, 4, 1), SERIE[0]),
        ("Agentes, front-end React, histórico e roteador", date(2026, 4, 1), date(2026, 6, 15), SERIE[0]),
        ("Docker, OCR híbrido, chunking e primeiros testes", date(2026, 6, 15), date(2026, 8, 19), SERIE[0]),
        ("Auditoria do pipeline, Onda 0 e diferenciais", date(2026, 8, 19), date(2026, 9, 6), SERIE[2]),
        ("Etapa 1: índice (cosseno, tokens, coordenadas)", date(2026, 9, 6), date(2026, 9, 12), VERDE),
        ("Electron, interface nova, qwen2.5 e streaming", date(2026, 9, 12), date(2026, 9, 24), SERIE[2]),
        ("Backend gerenciado, shadcn, remoção e tema", date(2026, 9, 24), date(2026, 10, 8), SERIE[2]),
        ("Etapa 2: dossiê selado e tela do registro", date(2026, 10, 8), date(2026, 11, 4), VERDE),
        ("Etapa 3: parecer estruturado e relevância", date(2026, 11, 4), date(2026, 11, 10), VERDE),
        ("Etapa 4, REC-9 e pastas de conversas", date(2026, 11, 10), date(2026, 11, 11), VERDE),
        ("Vigência temporal e norma fora do acervo", date(2026, 11, 11), date(2026, 11, 18), VERDE),
        ("Etapas 5 e 6: análises do acervo inteiro", date(2026, 11, 18), date(2026, 11, 22), VERDE),
        ("Etapa 7: governança de dados e LGPD", date(2026, 11, 22), date(2026, 11, 23), VERDE),
    ]
    topo = h - 40
    lh = 21
    # meses
    for m in range(3, 12):
        dm = date(2026, m, 1)
        x = X(dm)
        c.saveState()
        c.setStrokeColor(CINZA_M)
        c.setLineWidth(0.4)
        c.line(x, 22, x, topo + 6)
        c.restoreState()
        nomes = {3: "mar", 4: "abr", 5: "mai", 6: "jun", 7: "jul", 8: "ago", 9: "set", 10: "out", 11: "nov"}
        rotulo(c, X(date(2026, m, 15)), topo + 12, nomes[m], 7.4, cor=black, bold=True)
    for i, (nm, a, b, cor) in enumerate(fases):
        y = topo - (i + 1) * lh + 3
        rotulo(c, 6, y + 5, nm, 7.0, align="l", cor=black)
        xa_, xb_ = X(a), max(X(b), X(a) + 3.5)
        c.saveState()
        c.setFillColor(cor)
        c.setStrokeColor(black)
        c.setLineWidth(0.4)
        c.rect(xa_, y, xb_ - xa_, 12, stroke=1, fill=1)
        c.restoreState()
    # commits
    commits = (["2026-03-05"] + ["2026-03-06"] * 3 + ["2026-03-08"] * 5 + ["2026-03-31", "2026-04-01", "2026-05-04", "2026-05-05", "2026-05-06",
               "2026-05-27", "2026-06-04", "2026-06-15", "2026-06-15", "2026-06-16", "2026-08-19", "2026-08-19", "2026-09-05", "2026-09-06",
               "2026-09-12", "2026-09-12", "2026-09-16", "2026-09-17", "2026-09-24", "2026-10-02", "2026-10-08", "2026-10-08",
               "2026-10-13", "2026-11-04", "2026-11-11", "2026-11-11", "2026-11-18", "2026-11-22", "2026-11-23"])
    assert len(commits) == 38, len(commits)
    yc = 12
    rotulo(c, 6, yc - 2, "38 commits (um ponto por commit)", 7.0, align="l", cor=black)
    n_rep = {}
    for s in commits:
        y_, m_, d_ = (int(x) for x in s.split("-"))
        c.saveState()
        c.setFillColor(black)
        c.circle(X(date(y_, m_, d_)) + (n_rep.get(s, 0)) * 3.2, yc, 1.6, stroke=0, fill=1)
        n_rep[s] = n_rep.get(s, 0) + 1
        c.restoreState()
    # legenda
    _legenda(c, [("construção do núcleo", SERIE[0]), ("revisão, interface e empacotamento", SERIE[2]), ("etapa do roteiro de diferenciais", VERDE)], 6, h - 14, w)
