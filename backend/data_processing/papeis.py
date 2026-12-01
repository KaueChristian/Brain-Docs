"""
O papel de cada documento na auditoria: REFERENCIA (a regra: norma, edital,
documento-modelo) ou EXAMINADO (o que se confere contra a regra: contrato,
relatorio, planilha de pagamentos).

Pre-requisito comum do diferencial #5 (o que a norma exige e nao esta
evidenciado: exigencias vem da referencia, evidencias do examinado) e do #4
(reconciliacao: a regra da referencia aplicada a cada linha do examinado;
comparacao de um documento contra o documento-modelo).

O papel tem um padrao deterministico, tirado do tipo que a ingestao gravou
(ING-4) e do titulo, e o auditor pode troca-lo na tela: a escolha dele vem na
requisicao (`papeis`) e sempre vence. O padrao nunca e palpite silencioso: o
parecer diz qual papel cada documento teve e de onde ele veio.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Collection, Dict, List, Literal, Optional

from data_processing.unidades import sem_acento

REFERENCIA = "referencia"
EXAMINADO = "examinado"
Papel = Literal["referencia", "examinado"]

# Tipos gravados pela ingestão (`metadata_extractor.PADROES_TIPO`) que são regra.
TIPOS_DE_REFERENCIA = {
    "lei", "decreto", "resolucao", "instrucao_normativa", "portaria", "acordao", "norma_tecnica", "edital",
}
# Documento que se declara modelo, padrão ou termo de referência é a régua, qualquer que seja o tipo.
_RE_MODELO = re.compile(r"\b(?:modelo|padrao|template|minuta|termo\s+de\s+referencia|check-?list|roteiro)\b")
EXTENSOES_DE_DADOS = (".csv", ".json")


@dataclass
class PapelDoDocumento:
    arquivo: str
    papel: Papel
    origem: Literal["auditor", "tipo", "titulo", "dados", "padrao"]
    motivo: str

    def como_dict(self) -> Dict[str, Any]:
        return {"arquivo": self.arquivo, "papel": self.papel, "origem": self.origem, "motivo": self.motivo}


def papel_padrao(arquivo: str, meta: Optional[Dict[str, Any]] = None, cabecalho: str = "") -> PapelDoDocumento:
    """O papel que o documento tem quando o auditor não escolheu (puro)."""
    if arquivo.lower().endswith(EXTENSOES_DE_DADOS):
        return PapelDoDocumento(arquivo, EXAMINADO, "dados", "planilha de dados: é o que se confere contra a regra")
    nome = sem_acento(os.path.splitext(arquivo)[0].replace("_", " ").replace("-", " "))
    titulo = sem_acento((cabecalho or "").split("\n", 1)[0][:200])
    if _RE_MODELO.search(nome) or _RE_MODELO.search(titulo):
        return PapelDoDocumento(arquivo, REFERENCIA, "titulo", "o documento se declara modelo, padrão ou termo de referência")
    tipo = str((meta or {}).get("tipo_documento") or "")
    if tipo in TIPOS_DE_REFERENCIA:
        return PapelDoDocumento(arquivo, REFERENCIA, "tipo", f"documento do tipo \"{tipo}\": é regra")
    rotulo = f"do tipo \"{tipo}\"" if tipo and tipo != "indeterminado" else "sem tipo normativo"
    return PapelDoDocumento(arquivo, EXAMINADO, "tipo" if tipo and tipo != "indeterminado" else "padrao",
                            f"documento {rotulo}: é o que se confere")


@dataclass
class PapeisDaAuditoria:
    """O papel de cada documento da consulta, como foi decidido (vai para o parecer)."""
    itens: List[PapelDoDocumento] = field(default_factory=list)

    def de(self, papel: str) -> List[str]:
        return [i.arquivo for i in self.itens if i.papel == papel]

    def papel_de(self, arquivo: str) -> Optional[str]:
        return next((i.papel for i in self.itens if i.arquivo == arquivo), None)

    def como_dict(self) -> List[Dict[str, Any]]:
        return [i.como_dict() for i in self.itens]

    @classmethod
    def de_dict(cls, dados) -> "PapeisDaAuditoria":
        itens = []
        for d in dados or []:
            if isinstance(d, dict) and d.get("papel") in (REFERENCIA, EXAMINADO):
                itens.append(PapelDoDocumento(str(d.get("arquivo") or ""), d["papel"], d.get("origem") or "padrao",
                                              str(d.get("motivo") or "")))
        return cls(itens)


def resolver_papeis(
    arquivos: Collection[str],
    escolhidos: Optional[Dict[str, str]] = None,
    metas: Optional[Dict[str, Dict[str, Any]]] = None,
    cabecalhos: Optional[Dict[str, str]] = None,
) -> PapeisDaAuditoria:
    """O papel de cada arquivo: o que o auditor escolheu (`escolhidos`) ou o padrão."""
    itens = []
    for nome in sorted(arquivos):
        escolha = (escolhidos or {}).get(nome)
        if escolha in (REFERENCIA, EXAMINADO):
            itens.append(PapelDoDocumento(nome, escolha, "auditor", "escolhido pelo auditor na auditoria"))
        else:
            itens.append(papel_padrao(nome, (metas or {}).get(nome), (cabecalhos or {}).get(nome, "")))
    return PapeisDaAuditoria(itens)


def papeis_do_acervo(arquivos: Collection[str], escolhidos: Optional[Dict[str, str]] = None) -> PapeisDaAuditoria:
    """`resolver_papeis` com os metadados e o começo do texto que o índice guarda."""
    from data_processing.unidades import metadados_do_arquivo, unidades_do_arquivo

    metas, cabecalhos = {}, {}
    for nome in arquivos:
        if nome.lower().endswith(EXTENSOES_DE_DADOS):
            continue
        metas[nome] = metadados_do_arquivo(nome)
        primeiras = unidades_do_arquivo(nome)[:1]
        cabecalhos[nome] = primeiras[0].texto if primeiras else ""
    return resolver_papeis(arquivos, escolhidos, metas, cabecalhos)


def descrever_papeis(papeis: PapeisDaAuditoria, arquivos: Optional[Collection[str]] = None) -> str:
    """'Referência: A, B. Examinado: C.' — só os arquivos pedidos, quando `arquivos` vem."""
    alvo = set(arquivos) if arquivos is not None else None
    ref = [a for a in papeis.de(REFERENCIA) if alvo is None or a in alvo]
    exa = [a for a in papeis.de(EXAMINADO) if alvo is None or a in alvo]
    partes = []
    if ref:
        partes.append(f"referência: {', '.join(ref)}")
    if exa:
        partes.append(f"examinado: {', '.join(exa)}")
    return "; ".join(partes) or "nenhum documento"
