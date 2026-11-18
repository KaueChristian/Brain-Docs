"""
Ceticismo ativo (diferencial #5), fatia deterministica: norma citada no trecho
em que o parecer se apoia e que NAO esta no acervo da auditoria.

O que ja havia: o guarda-corpo do BUG-PRM-2 pega a norma que a PERGUNTA cita e
que nao esta no contexto. Faltava o outro lado do criterio de aceite do §2
("apontar uma citacao normativa que nao existe na base de referencia"): o
fundamento do parecer pode ser um trecho verdadeiro do documento ("...sancoes
previstas nos artigos 155 a 163 da Lei no 14.133/2021") que remete a uma norma
cujo texto o sistema nunca leu. Um RAG generico repete a remissao como se ela
estivesse conferida; aqui ela vira achado.

Decisoes (PROJECT_CONTEXT §7, 18/11/2026):
- Gatilho: so as normas citadas nos trechos da Base Normativa que o codigo
  CONFERIU no documento. Toda norma citada por todo documento seria ruido (todo
  contrato cita lei), e trecho que o modelo inventou nao prova remissao nenhuma.
- "No acervo" quer dizer na AUDITORIA (REC-9): a norma que so existe em outra
  auditoria tambem nao foi lida nesta consulta, e o achado diz onde ela esta.
- Nao repete o que outro guarda-corpo ja disse: a norma da pergunta (citacao
  inexistente) e a norma revogadora de um desvio de vigencia (o #2 ja diz que
  ela "nao consta no acervo").
- Sem registro de normas (indice vazio, ou o registro falhou), nao conclui
  nada: sem saber o que o acervo tem, "ausente" seria palpite.

Este modulo e puro: quem sabe do indice e `vigencia_acervo.normas_do_acervo`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from data_processing.vigencia import ChaveNorma, mesma_norma, normas_no_texto

# Uma citação de verdade traz "nº", ano, ponto de milhar ou é uma NBC. Sem isso,
# o reconhecedor de normas casa "a Lei em 2020" (órgão "em", número 2020).
_RE_PARECE_CITACAO = re.compile(r"\bn[ºo°.]|\bn[uú]mero\b|/\s*\d{4}|\d\.\d{3}|^NBC\b", re.IGNORECASE)


def _como_chave(valor: Any) -> Optional[ChaveNorma]:
    if isinstance(valor, (list, tuple)) and len(valor) == 3:
        return str(valor[0]), str(valor[1]), str(valor[2])
    return None


@dataclass
class NormasDoAcervo:
    """
    Quais normas o acervo TEM como documento próprio, congelado na consulta (vai
    para o dossiê: a reexecução confere contra o mesmo acervo).
    """
    # arquivo -> identidade (tipo, número, ano), só documentos normativos
    da_auditoria: Dict[str, List[str]] = field(default_factory=dict)
    de_fora: Dict[str, List[str]] = field(default_factory=dict)
    arquivos_no_registro: int = 0
    com_recorte: bool = False
    erro: str = ""

    @property
    def disponivel(self) -> bool:
        return self.arquivos_no_registro > 0 and not self.erro

    def onde_esta(self, chave: ChaveNorma) -> Tuple[Optional[str], Optional[str]]:
        """(arquivo na auditoria, arquivo de outra auditoria) que É esta norma."""
        dentro = next((a for a, i in self.da_auditoria.items() if mesma_norma(_como_chave(i), chave)), None)
        fora = next((a for a, i in self.de_fora.items() if mesma_norma(_como_chave(i), chave)), None)
        return dentro, fora

    def como_dict(self) -> Dict[str, Any]:
        dados = {"da_auditoria": dict(self.da_auditoria), "de_fora": dict(self.de_fora),
                 "arquivos_no_registro": self.arquivos_no_registro, "com_recorte": self.com_recorte}
        if self.erro:
            dados["erro"] = self.erro
        return dados

    @classmethod
    def de_dict(cls, dados: Optional[Dict[str, Any]]) -> Optional["NormasDoAcervo"]:
        if not isinstance(dados, dict):
            return None
        return cls(
            da_auditoria=dict(dados.get("da_auditoria") or {}), de_fora=dict(dados.get("de_fora") or {}),
            arquivos_no_registro=int(dados.get("arquivos_no_registro") or 0),
            com_recorte=bool(dados.get("com_recorte")), erro=dados.get("erro") or "",
        )


@dataclass
class CitacaoSemLastro:
    """Uma norma citada no fundamento do parecer cujo texto não está na auditoria."""
    arquivo: str               # o documento que a cita
    pagina: Optional[int]      # a página do trecho que a cita
    citacao: str               # como está no documento: "Lei nº 14.133/2021"
    chave: ChaveNorma
    em_outra_auditoria: Optional[str] = None
    # O texto do fundamento que contém a citação: é DENTRO dele que ela é
    # localizada, e não no documento inteiro (que pode citar a mesma lei em
    # outro lugar — o cabeçalho do contrato, por exemplo).
    fundamento: str = ""


def citacoes_sem_lastro(
    fundamentos: List[Tuple[str, Optional[int], str]],
    normas: NormasDoAcervo,
    ja_apontadas: Optional[List[Optional[ChaveNorma]]] = None,
) -> List[CitacaoSemLastro]:
    """
    `fundamentos`: (arquivo, página, texto) de cada trecho CONFERIDO da Base
    Normativa. Devolve cada norma citada neles que não está na auditoria e não
    foi apontada por outro guarda-corpo — uma vez só por norma ("Lei nº 14.133"
    e "Lei nº 14.133/2021" são a mesma).
    """
    if not normas.disponivel:
        return []
    vistas: List[ChaveNorma] = [c for c in (ja_apontadas or []) if c]
    saida: List[CitacaoSemLastro] = []
    for arquivo, pagina, texto in fundamentos:
        for ini, fim, chave in normas_no_texto(texto):
            citacao = re.sub(r"\s+", " ", texto[ini:fim]).strip()
            if not _RE_PARECE_CITACAO.search(citacao):
                continue
            if any(mesma_norma(chave, v) for v in vistas):
                continue
            na_auditoria, fora = normas.onde_esta(chave)
            # Inclui o documento citando a si mesmo ("RESOLUÇÃO CFC Nº 1.203/2009"):
            # ele está no contexto, logo na auditoria.
            if na_auditoria:
                continue
            vistas.append(chave)
            saida.append(CitacaoSemLastro(arquivo, pagina, citacao, chave, fora, texto))
    return saida


def descrever_sem_lastro(c: CitacaoSemLastro, com_recorte: bool) -> str:
    onde = "nesta auditoria" if com_recorte else "no acervo"
    artigo = "ao" if c.chave[0].startswith(("decreto", "acordao")) else "à"
    texto = (f"O trecho em que o parecer se apoia remete {artigo} {c.citacao}, que não consta {onde}: "
             "o que ela estabelece não foi lido nem conferido pelo sistema, e o parecer não pode afirmá-lo.")
    if c.em_outra_auditoria:
        texto += f" Ela está no acervo como \"{c.em_outra_auditoria}\", mas fora desta auditoria."
    return texto
