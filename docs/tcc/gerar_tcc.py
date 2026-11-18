# -*- coding: utf-8 -*-
"""Gera `docs/TCC_Brain-Docs.pdf` (ABNT NBR 14724:2024) a partir do conteúdo em `conteudo*.py`.

Uso (a partir da raiz do repositório, com o venv do backend, que já tem o ReportLab):
    venv\\Scripts\\python.exe docs\\tcc\\gerar_tcc.py

Opcional: `pip install pyphen` (ou TCC_PYLIB=<pasta com o pyphen>) liga a hifenização em português.
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
if os.environ.get("TCC_PYLIB"):
    sys.path.insert(0, os.environ["TCC_PYLIB"])

from reportlab.lib.units import cm
from reportlab.platypus import NextPageTemplate, PageBreak, Paragraph, Spacer

import abnt
from abnt import ESTILO, Doc, Livro, fmt, nova_lista, novo_toc, registrar_fontes
import capas
import conteudo
from metadados import META

SAIDA = os.path.join(os.path.dirname(AQUI), "TCC_Brain-Docs.pdf")


def montar(L):
    s = L.story
    # capa -> folha de rosto -> folha de aprovação -> resto do pré-textual
    s += [Spacer(1, 1), NextPageTemplate("rosto"), PageBreak(),
          Spacer(1, 1), NextPageTemplate("aprov"), PageBreak(),
          Spacer(1, 1), NextPageTemplate("pre"), PageBreak()]

    # RESUMO e ABSTRACT
    L.titulo_sem_numero("RESUMO", toc=False, nova_pagina=False)
    s.append(Paragraph(L._txt(conteudo.RESUMO), ESTILO["resumo"]))
    s.append(Spacer(1, 14))
    s.append(Paragraph(L._txt("**Palavras-chave:** " + conteudo.PALAVRAS_CHAVE), ESTILO["resumo"]))
    L.titulo_sem_numero("ABSTRACT", toc=False)
    s.append(Paragraph(L._txt(conteudo.ABSTRACT), ESTILO["abstract"]))
    s.append(Spacer(1, 14))
    s.append(Paragraph(L._txt("**Keywords:** " + conteudo.KEYWORDS), ESTILO["abstract"]))

    # listas de ilustrações (cada uma em página própria)
    for tipo, titulo in (("LOF", "LISTA DE FIGURAS"), ("LOG", "LISTA DE GRÁFICOS"),
                         ("LOQ", "LISTA DE QUADROS"), ("LOT", "LISTA DE TABELAS")):
        if L.reg.get("_tem_" + tipo, True):
            L.titulo_sem_numero(titulo, toc=False)
            s.append(nova_lista(tipo))

    # lista de abreviaturas e siglas
    L.titulo_sem_numero("LISTA DE ABREVIATURAS E SIGLAS", toc=False)
    for sigla, sig in sorted(conteudo.SIGLAS, key=lambda x: x[0].upper()):
        s.append(Paragraph(L._txt(f"**{sigla}** – {sig}"), ESTILO["sigla"]))

    # sumário
    L.titulo_sem_numero("SUMÁRIO", toc=False)
    s.append(novo_toc())

    # parte textual e pós-textual
    s.append(NextPageTemplate("texto"))
    conteudo.corpo(L)
    return L


def construir(reg):
    L = montar_livro(reg)
    return L


def montar_livro(reg):
    L = Livro(reg)
    montar(L)
    return L


def principal():
    abnt.registrar_fontes()
    # 1ª passada: só para descobrir a numeração de figuras, quadros e seções
    L1 = montar_livro({})
    reg = dict(L1.novo)
    for tipo, chave in (("LOF", "f"), ("LOG", "g"), ("LOQ", "q"), ("LOT", "t")):
        reg["_tem_" + tipo] = L1.cont[chave] > 0
    # 2ª passada: referências cruzadas resolvidas
    L2 = montar_livro(reg)
    falta = abnt.glifos_ausentes(L2.textos + [conteudo.RESUMO, conteudo.ABSTRACT])
    if falta:
        print("ATENÇÃO — glifos que a Times New Roman não tem:", falta)
    if "?" in "".join(t for t in L2.textos if "?" == t.strip()):
        pass
    doc = Doc(SAIDA, META, capas.capa(META), capas.rosto(META), capas.aprovacao(META))
    doc.multiBuild(L2.story)
    print("PDF:", SAIDA, "· páginas físicas:", doc.page)
    return L2


if __name__ == "__main__":
    principal()
