# -*- coding: utf-8 -*-
"""Conteúdo do TCC: junta as partes na ordem do documento."""
from conteudo_1 import (ABSTRACT, KEYWORDS, PALAVRAS_CHAVE, RESUMO, SIGLAS, parte_introducao,  # noqa: F401
                        parte_problema)
from conteudo_2a import parte_metodologia, parte_referencial, parte_requisitos
from conteudo_2b import parte_arquitetura
from conteudo_2c import parte_defeitos, parte_limites, parte_resultados
from conteudo_3 import parte_apendices, parte_artefatos, parte_conclusao, parte_referencias


def corpo(L):
    parte_introducao(L)
    parte_problema(L)
    parte_metodologia(L)      # abre a seção 3 (Desenvolvimento) e a subseção 3.1
    parte_referencial(L)
    parte_requisitos(L)
    parte_arquitetura(L)
    parte_resultados(L)
    parte_defeitos(L)
    parte_limites(L)
    parte_artefatos(L)
    parte_conclusao(L)
    parte_referencias(L)
    parte_apendices(L)
