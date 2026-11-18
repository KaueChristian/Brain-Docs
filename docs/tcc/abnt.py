# -*- coding: utf-8 -*-
"""Motor de layout do trabalho acadêmico (ABNT NBR 14724:2024) sobre o ReportLab.

Regras aplicadas (conferidas no texto da norma, via guia de normalização da UFV 2025):
- A4; margens esquerda e superior de 3 cm, direita e inferior de 2 cm;
- Times New Roman 12, cor preta; entrelinhas 1,5 no texto; espaço simples em citações
  longas, legendas, notas, referências, resumo e natureza do trabalho;
- a capa não é contada nem numerada; as folhas pré-textuais são contadas a partir da
  folha de rosto, mas não numeradas; a numeração impressa começa na primeira folha da
  parte textual, no canto superior direito, a 2 cm da borda superior e da direita;
- seções primárias começam em nova página; títulos sem indicativo numérico (resumo,
  listas, sumário, referências, apêndices) são centralizados;
- ilustrações: palavra designativa + número + travessão + título acima; fonte abaixo.
"""
import os
import re
from collections import defaultdict

from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, Image, KeepTogether,
                                NextPageTemplate, PageBreak, PageTemplate, Paragraph,
                                Preformatted, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.lib.utils import ImageReader

try:  # hifenização é opcional: sem `pyphen` o texto só fica um pouco menos regular
    import pyphen  # noqa: F401
    HIFEN = "pt_BR"
except Exception:  # pragma: no cover
    HIFEN = None

W, H = A4
M_ESQ, M_DIR, M_SUP, M_INF = 3 * cm, 2 * cm, 3 * cm, 2 * cm
LARG = W - M_ESQ - M_DIR  # 16 cm
ALT = H - M_SUP - M_INF
LEAD = 20.7  # entrelinhas 1,5 (o 1,5 do Word sobre a altura natural da Times 12)
LEAD1 = 14.0  # espaço simples


# ----------------------------------------------------------------------------- fontes
def _achar(*nomes):
    pastas = [r"C:\Windows\Fonts", "/usr/share/fonts/truetype/msttcorefonts",
              "/usr/share/fonts/truetype/liberation", "/Library/Fonts", "/System/Library/Fonts/Supplemental"]
    for p in pastas:
        for n in nomes:
            f = os.path.join(p, n)
            if os.path.exists(f):
                return f
    raise FileNotFoundError(f"fonte não encontrada: {nomes}")


def registrar_fontes():
    pdfmetrics.registerFont(TTFont("TNR", _achar("times.ttf", "LiberationSerif-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("TNR-B", _achar("timesbd.ttf", "LiberationSerif-Bold.ttf")))
    pdfmetrics.registerFont(TTFont("TNR-I", _achar("timesi.ttf", "LiberationSerif-Italic.ttf")))
    pdfmetrics.registerFont(TTFont("TNR-BI", _achar("timesbi.ttf", "LiberationSerif-BoldItalic.ttf")))
    registerFontFamily("TNR", normal="TNR", bold="TNR-B", italic="TNR-I", boldItalic="TNR-BI")
    pdfmetrics.registerFont(TTFont("Sans", _achar("arial.ttf", "LiberationSans-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("Sans-B", _achar("arialbd.ttf", "LiberationSans-Bold.ttf")))
    pdfmetrics.registerFont(TTFont("Sans-I", _achar("ariali.ttf", "LiberationSans-Italic.ttf")))
    pdfmetrics.registerFont(TTFont("Sans-BI", _achar("arialbi.ttf", "LiberationSans-BoldItalic.ttf")))
    registerFontFamily("Sans", normal="Sans", bold="Sans-B", italic="Sans-I", boldItalic="Sans-BI")
    pdfmetrics.registerFont(TTFont("Mono", _achar("consola.ttf", "LiberationMono-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("Mono-B", _achar("consolab.ttf", "LiberationMono-Bold.ttf")))
    registerFontFamily("Mono", normal="Mono", bold="Mono-B", italic="Mono", boldItalic="Mono-B")


def glifos_ausentes(textos):
    """Caracteres usados no texto que a Times New Roman não tem (viram quadradinho)."""
    face = pdfmetrics.getFont("TNR").face
    falta = {}
    for t in textos:
        for ch in re.sub(r"<[^>]+>", "", t):
            if ch in "\n\t\u00a0 ":
                continue
            if ord(ch) not in face.charToGlyph:
                falta[ch] = falta.get(ch, 0) + 1
    return falta


# ----------------------------------------------------------------------------- estilos
def _st(nome, **kw):
    base = dict(fontName="TNR", fontSize=12, leading=LEAD, textColor="black", alignment=TA_JUSTIFY,
                allowWidows=0, allowOrphans=0)
    if HIFEN:
        base.update(hyphenationLang=HIFEN, hyphenationMinWordLength=6)
    base.update(kw)
    return ParagraphStyle(nome, **base)


ESTILO = {
    "corpo": _st("corpo", firstLineIndent=1.25 * cm),
    "corpo0": _st("corpo0"),
    "alinea": _st("alinea", leftIndent=2.0 * cm, bulletIndent=1.25 * cm, bulletFontName="TNR", bulletFontSize=12),
    "citacao": _st("citacao", fontSize=10, leading=12, leftIndent=4 * cm, spaceBefore=6, spaceAfter=14),
    "legenda": _st("legenda", fontSize=10, leading=12.5, alignment=TA_LEFT, spaceBefore=8, spaceAfter=4,
                   keepWithNext=1, hyphenationLang=None),
    "fonte": _st("fonte", fontSize=10, leading=12.5, alignment=TA_LEFT, spaceBefore=3, spaceAfter=14,
                 hyphenationLang=None),
    "nota": _st("nota", fontSize=10, leading=12.5, alignment=TA_LEFT, spaceBefore=0, spaceAfter=0,
                hyphenationLang=None),
    "celula": _st("celula", fontSize=10, leading=12, alignment=TA_LEFT, hyphenationLang=None),
    "celula_b": _st("celula_b", fontName="TNR-B", fontSize=10, leading=12, alignment=TA_LEFT, hyphenationLang=None),
    "celula_c": _st("celula_c", fontSize=10, leading=12, alignment=TA_CENTER, hyphenationLang=None),
    "celula_cb": _st("celula_cb", fontName="TNR-B", fontSize=10, leading=12, alignment=TA_CENTER, hyphenationLang=None),
    "ref": _st("ref", leading=LEAD1, alignment=TA_LEFT, spaceAfter=LEAD1, hyphenationLang=None),
    "resumo": _st("resumo", leading=LEAD1 + 0.5, firstLineIndent=0),
    "abstract": _st("abstract", leading=LEAD1 + 0.5, firstLineIndent=0, hyphenationLang=("en_US" if HIFEN else None)),
    "tit_central": _st("tit_central", fontName="TNR-B", alignment=TA_CENTER, spaceAfter=LEAD, keepWithNext=1,
                       hyphenationLang=None),
    "h1": _st("h1", fontName="TNR-B", alignment=TA_LEFT, spaceBefore=LEAD, spaceAfter=LEAD, keepWithNext=1,
              hyphenationLang=None),
    "h2": _st("h2", fontName="TNR-B", alignment=TA_LEFT, spaceBefore=LEAD, spaceAfter=LEAD, keepWithNext=1,
              hyphenationLang=None),
    "h3": _st("h3", fontName="TNR-I", alignment=TA_LEFT, spaceBefore=LEAD, spaceAfter=LEAD, keepWithNext=1,
              hyphenationLang=None),
    "h4": _st("h4", alignment=TA_LEFT, spaceBefore=LEAD, spaceAfter=LEAD, keepWithNext=1, hyphenationLang=None),
    "toc0": _st("toc0", fontName="TNR-B", leading=13.6, alignment=TA_LEFT, spaceBefore=4, hyphenationLang=None,
                leftIndent=0, rightIndent=22),
    "toc1": _st("toc1", fontName="TNR-B", leading=13.6, alignment=TA_LEFT, spaceBefore=1, hyphenationLang=None,
                leftIndent=0.0 * cm, rightIndent=22),
    "toc2": _st("toc2", fontName="TNR-I", leading=13.6, alignment=TA_LEFT, spaceBefore=0, hyphenationLang=None,
                leftIndent=0.0 * cm, rightIndent=22),
    "toc3": _st("toc3", leading=13.6, alignment=TA_LEFT, spaceBefore=0, hyphenationLang=None,
                leftIndent=0.0 * cm, rightIndent=22),
    "lista": _st("lista", leading=13.6, alignment=TA_LEFT, spaceBefore=2.5, hyphenationLang=None, rightIndent=22),
    "sigla": _st("sigla", leading=LEAD1, alignment=TA_LEFT, spaceAfter=4, hyphenationLang=None),
    "codigo": ParagraphStyle("codigo", fontName="Mono", fontSize=8.0, leading=9.8, textColor="black",
                             leftIndent=0.3 * cm),
}


_RE_COD = re.compile(r"`([^`]+)`")


def fmt(t):
    """Markup mínimo: **negrito**, __itálico__, `código`; o resto é escapado."""
    partes = _RE_COD.split(t)
    out = []
    for i, s in enumerate(partes):
        s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if i % 2:
            out.append(f'<font name="Mono" size="10.5">{s}</font>')
        else:
            s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
            s = re.sub(r"__(.+?)__", r"<i>\1</i>", s)
            s = re.sub(r"(?<![:/])//(.+?)(?<![:/])//", r"<i>\1</i>", s)
            out.append(s)
    return "".join(out)


# ----------------------------------------------------------------------------- flowables
class Legenda(Paragraph):
    """Legenda de ilustração/tabela; avisa as listas (figuras, gráficos, quadros, tabelas)."""

    def __init__(self, texto, estilo, notify):
        super().__init__(texto, estilo)
        self._notify = notify


class TituloSecao(Paragraph):
    def __init__(self, texto, estilo, notify, bullet=None):
        super().__init__(texto, estilo, bulletText=bullet)
        self._notify = notify


class Diagrama(Flowable):
    """Desenho vetorial: `fn(canvas, largura, altura)` com origem no canto inferior esquerdo."""

    def __init__(self, largura, altura, fn):
        super().__init__()
        self.width, self.height, self.fn = largura, altura, fn
        self.hAlign = "CENTER"

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        self.canv.saveState()
        self.fn(self.canv, self.width, self.height)
        self.canv.restoreState()


class ListaDe(TableOfContents):
    """Lista de figuras/gráficos/quadros/tabelas: um índice que ouve um tipo de aviso próprio."""

    def __init__(self, tipo, **kw):
        super().__init__(**kw)
        self.tipo = tipo

    def notify(self, kind, stuff):
        if kind == self.tipo:
            self.addEntry(*stuff)


class Doc(BaseDocTemplate):
    def __init__(self, arquivo, meta, desenhar_capa, desenhar_rosto, desenhar_aprov, **kw):
        super().__init__(arquivo, pagesize=A4, leftMargin=M_ESQ, rightMargin=M_DIR, topMargin=M_SUP,
                         bottomMargin=M_INF, title=meta["titulo_pdf"], author=", ".join(meta["autores"]),
                         subject=meta["assunto"], keywords=meta["palavras_chave_pdf"], creator="Brain-Docs · docs/tcc",
                         **kw)
        self.meta = meta
        quadro = Frame(M_ESQ, M_INF, LARG, ALT, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
                       id="corpo")
        self.addPageTemplates([
            PageTemplate(id="capa", frames=[quadro], onPage=desenhar_capa),
            PageTemplate(id="rosto", frames=[quadro], onPage=desenhar_rosto),
            PageTemplate(id="aprov", frames=[quadro], onPage=desenhar_aprov),
            PageTemplate(id="pre", frames=[quadro]),
            PageTemplate(id="texto", frames=[quadro], onPage=self._numerar),
        ])

    @staticmethod
    def _numerar(canv, doc):
        # a capa não conta: a folha de rosto é a página 1; a numeração aparece só no texto
        n = canv.getPageNumber() - 1
        canv.saveState()
        canv.setFont("TNR", 10)
        canv.drawRightString(W - 2 * cm, H - 2 * cm - 8, str(n))
        canv.restoreState()

    def afterFlowable(self, f):
        nt = getattr(f, "_notify", None)
        if not nt:
            return
        kind, nivel, texto, chave = nt
        pagina = self.page - 1
        self.notify(kind, (nivel, texto, pagina, chave))
        self.canv.bookmarkPage(chave)
        if kind == "TOCEntry":
            self.canv.addOutlineEntry(re.sub(r"<[^>]+>", "", texto), chave, level=min(nivel, 2), closed=nivel >= 1)


# ----------------------------------------------------------------------------- livro
class Livro:
    """Acumula a história do documento. Roda-se duas vezes: a 1ª descobre a numeração das
    ilustrações e seções; a 2ª já resolve as referências cruzadas ({f:chave}, {s:chave}...)."""

    ROTULO = {"f": "Figura", "g": "Gráfico", "q": "Quadro", "t": "Tabela"}
    AVISO = {"f": "LOF", "g": "LOG", "q": "LOQ", "t": "LOT"}

    def __init__(self, reg=None):
        self.reg = reg or {}
        self.novo = {}
        self.story = []
        self.sec = [0, 0, 0, 0]
        self.cont = defaultdict(int)
        self.textos = []
        self.apend = 0
        self.ap_chave = 0

    # -- referências -------------------------------------------------------
    _RE_REF = re.compile(r"\{([fgqtsa]):([\w\-]+)\}")

    def _res(self, m):
        tipo, chave = m.group(1), m.group(2)
        v = self.reg.get(f"{tipo}:{chave}")
        if v is None:
            return "?"
        return v

    def resolve(self, t):
        return self._RE_REF.sub(self._res, t)

    def _txt(self, t):
        t = self.resolve(t)
        self.textos.append(t)
        return fmt(t)

    # -- blocos de texto ---------------------------------------------------
    def p(self, t, estilo="corpo"):
        self.story.append(Paragraph(self._txt(t), ESTILO[estilo]))

    def p0(self, t):
        self.p(t, "corpo0")

    def alineas(self, itens, final="."):
        n = len(itens)
        for i, it in enumerate(itens):
            fim = ";" if i < n - 1 else final
            it = it.rstrip(".;") + fim
            self.story.append(Paragraph(self._txt(it), ESTILO["alinea"], bulletText=f"{chr(97 + i)})"))

    def citacao(self, t):
        self.story.append(Paragraph(self._txt(t), ESTILO["citacao"]))

    def codigo(self, texto, largura=LARG):
        self.textos.append(texto)
        self.story.append(Spacer(1, 4))
        self.story.append(Preformatted(texto, ESTILO["codigo"]))
        self.story.append(Spacer(1, 6))

    def pagina_nova(self):
        self.story.append(PageBreak())

    def espaco(self, pts):
        self.story.append(Spacer(1, pts))

    # -- títulos -----------------------------------------------------------
    def _titulo(self, nivel, texto, chave_usuario=None):
        self.sec[nivel - 1] += 1
        for i in range(nivel, 4):
            self.sec[i] = 0
        numero = ".".join(str(x) for x in self.sec[:nivel])
        chave = f"sec-{numero}"
        if chave_usuario:
            self.novo[f"s:{chave_usuario}"] = numero
        est = ESTILO[f"h{nivel}"]
        texto_show = texto.upper() if nivel == 1 else texto
        w = pdfmetrics.stringWidth(numero + " ", est.fontName, est.fontSize) + 2
        est2 = ParagraphStyle(f"h{nivel}_{numero}", parent=est, leftIndent=w, bulletIndent=0,
                              bulletFontName=est.fontName, bulletFontSize=est.fontSize)
        self.textos.append(texto)
        self.story.append(TituloSecao(fmt(texto_show), est2,
                                      ("TOCEntry", nivel - 1, f"{numero}\u00a0\u00a0{fmt(texto_show)}", chave),
                                      bullet=numero))

    def h1(self, texto, chave=None):
        self.story.append(PageBreak())
        self._titulo(1, texto, chave)

    def h2(self, texto, chave=None):
        self._titulo(2, texto, chave)

    def h3(self, texto, chave=None):
        self._titulo(3, texto, chave)

    def h4(self, texto, chave=None):
        self._titulo(4, texto, chave)

    def titulo_sem_numero(self, texto, toc=True, nova_pagina=True):
        if nova_pagina:
            self.story.append(PageBreak())
        chave = f"sn-{len(self.story)}"
        self.story.append(TituloSecao(fmt(texto), ESTILO["tit_central"],
                                      ("TOCEntry", 0, fmt(texto), chave) if toc else ("NADA", 0, "", chave)))

    def apendice(self, titulo, chave=None):
        self.apend += 1
        letra = chr(64 + self.apend)
        if chave:
            self.novo[f"a:{chave}"] = f"Apêndice {letra}"
        self.story.append(PageBreak())
        t = f"APÊNDICE {letra} – {titulo.upper()}"
        k = f"ap-{letra}"
        self.story.append(TituloSecao(fmt(t), ESTILO["tit_central"], ("TOCEntry", 0, fmt(t), k)))

    # -- ilustrações e tabelas ---------------------------------------------
    def _legenda(self, tipo, chave, titulo):
        self.cont[tipo] += 1
        n = self.cont[tipo]
        rot = self.ROTULO[tipo]
        self.novo[f"{tipo}:{chave}"] = f"{rot} {n}"
        self.textos.append(titulo)
        texto = f"{rot} {n} – {titulo}"
        return Legenda(f"<b>{rot} {n}</b> – {fmt(self.resolve(titulo))}", ESTILO["legenda"],
                       (self.AVISO[tipo], 0, f"{rot} {n} – {fmt(self.resolve(titulo))}", f"{tipo}-{chave}"))

    def _fonte(self, fonte, nota=None):
        itens = [Paragraph(self._txt(f"Fonte: {fonte}"), ESTILO["fonte"] if not nota else ESTILO["nota"])]
        if nota:
            itens.append(Paragraph(self._txt(f"Nota: {nota}"), ESTILO["fonte"]))
        return itens

    def fig(self, chave, titulo, conteudo, fonte="Elaborado pelo autor (2026).", nota=None, tipo="f"):
        corpo = [self._legenda(tipo, chave, titulo), conteudo] + self._fonte(fonte, nota)
        self.story.append(KeepTogether(corpo))

    def imagem(self, chave, titulo, caminho, largura_cm=16.0, altura_max_cm=17.5, fonte="Elaborado pelo autor (2026).",
               nota=None, tipo="f"):
        iw, ih = ImageReader(caminho).getSize()
        w = largura_cm * cm
        h = w * ih / iw
        if h > altura_max_cm * cm:
            h = altura_max_cm * cm
            w = h * iw / ih
        im = Image(caminho, width=w, height=h)
        im.hAlign = "CENTER"
        self.fig(chave, titulo, im, fonte, nota, tipo)

    def diagrama(self, chave, titulo, altura_pts, fn, fonte="Elaborado pelo autor (2026).", nota=None, tipo="f",
                 largura=LARG):
        self.fig(chave, titulo, Diagrama(largura, altura_pts, fn), fonte, nota, tipo)

    def _celulas(self, linhas, estilos_col, cab=False):
        out = []
        for r, linha in enumerate(linhas):
            nova = []
            for c, cel in enumerate(linha):
                est = estilos_col[c]
                if r == 0 and cab:
                    est = est + "_b" if not est.endswith("_c") else "celula_cb"
                nova.append(Paragraph(self._txt(str(cel)), ESTILO[est]))
            out.append(nova)
        return out

    def quadro(self, chave, titulo, cabecalho, linhas, larguras_cm, fonte="Elaborado pelo autor (2026).", nota=None,
               manter=True):
        """Quadro: conteúdo textual, com bordas fechadas."""
        est = ["celula"] * len(cabecalho)
        dados = self._celulas([cabecalho] + linhas, est, cab=True)
        t = Table(dados, colWidths=[x * cm for x in larguras_cm], repeatRows=1, hAlign="CENTER")
        t.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, "black"), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (-1, 0), "#e6e6e6"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        self._tabela("q", chave, titulo, t, fonte, nota, manter and len(linhas) <= 9)

    def tabela(self, chave, titulo, cabecalho, linhas, larguras_cm, alinhar=None, fonte="Elaborado pelo autor (2026).",
               nota=None, manter=True):
        """Tabela (IBGE): sem fechamento lateral; filetes no topo, sob o cabeçalho e no pé."""
        n = len(cabecalho)
        alinhar = alinhar or ["l"] + ["c"] * (n - 1)
        est = ["celula" if a == "l" else "celula_c" for a in alinhar]
        dados = self._celulas([cabecalho] + linhas, est, cab=True)
        t = Table(dados, colWidths=[x * cm for x in larguras_cm], repeatRows=1, hAlign="CENTER")
        t.setStyle(TableStyle([
            ("LINEABOVE", (0, 0), (-1, 0), 1.0, "black"), ("LINEBELOW", (0, 0), (-1, 0), 0.5, "black"),
            ("LINEBELOW", (0, -1), (-1, -1), 1.0, "black"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ]))
        self._tabela("t", chave, titulo, t, fonte, nota, manter and len(linhas) <= 12)

    def _tabela(self, tipo, chave, titulo, t, fonte, nota, manter):
        leg = self._legenda(tipo, chave, titulo)
        rodape = self._fonte(fonte, nota)
        if manter:
            self.story.append(KeepTogether([leg, t] + rodape))
        else:
            self.story.extend([leg, t] + rodape)

    # -- referências ------------------------------------------------------
    def referencias(self, itens):
        for it in sorted(itens, key=lambda s: re.sub(r"[^A-ZÀ-Ü]", "", s.upper().replace("**", "")[:40])):
            self.story.append(Paragraph(self._txt(it), ESTILO["ref"]))


def novo_toc(nivel_estilos=("toc0", "toc1", "toc2", "toc3")):
    toc = TableOfContents()
    toc.levelStyles = [ESTILO[n] for n in nivel_estilos]
    toc.dotsMinLevel = 0
    toc.rightColumnWidth = 22
    return toc


def nova_lista(tipo):
    ls = ListaDe(tipo)
    ls.levelStyles = [ESTILO["lista"]]
    ls.dotsMinLevel = 0
    ls.rightColumnWidth = 22
    return ls
