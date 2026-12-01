"""
Completude (diferencial #1): "todas as clausulas sobre X, sem excecao".

A busca normal (`vector_ops.recuperar_documentos`) entrega os ate 10 pais mais
relevantes acima do limiar (REC-2): otimiza relevancia, nao cobertura. Uma
pergunta de auditoria do tipo "liste todas as clausulas que tratam de garantia"
precisa do contrario -- ler TODO dispositivo de TODO documento da auditoria e
devolver cada um que trate do tema, dizendo quantos foram lidos e quais
documentos nao tem nenhum. Aqui isso e codigo, e nao algo que o modelo precise
lembrar:

- o pedido de completude e reconhecido na PERGUNTA ORIGINAL (`pede_completude`);
- o tema vira grupos de radicais (`tema_da_pergunta`): palavras ligadas por "e",
  "ou" ou virgula sao temas alternativos (qualquer um serve), palavras de uma
  mesma expressao ("garantia de execucao") precisam estar TODAS no dispositivo;
- a varredura (`varrer`) le cada unidade (`data_processing/unidades.py`) e
  guarda as que casam, com a frase em que o termo aparece.

E deterministica e auditavel: os termos procurados, o numero de dispositivos
lidos e os documentos sem ocorrencia vao para o parecer. O limite e declarado
la tambem: e varredura LEXICA (com variacao de genero, numero e sufixo), entao
um sinonimo que a pergunta nao traz ("caucao" para "garantia") nao e achado.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Collection, Dict, List, Optional, Sequence, Tuple

from data_processing.unidades import Unidade, frases, palavras, radical, sem_acento

# "todas as cláusulas", "todos os artigos", "sem exceção", "varredura completa",
# "em todos os documentos", "liste os dispositivos", "quantas vezes". O pedido é
# de cobertura, não de uma resposta.
_RE_PEDE_COMPLETUDE = re.compile(
    r"\btod[ao]s?\s+(?:as?\s+|os?\s+)?(?:cl[aá]usulas?|artigos?|dispositivos?|trechos?|passagens?|men[cç][oõ]es|"
    r"ocorr[eê]ncias?|refer[eê]ncias?|par[aá]grafos?|se[cç][oõ]es|itens|disposi[cç][oõ]es|partes|vezes|pontos)\b"
    r"|\bsem\s+exce[cç][aã]o\b|\bexaustiv|\bvarredura\b|\bvarr[ae]\b"
    r"|\bem\s+tod[oa]s\s+(?:os|as)\s+(?:documentos|arquivos|normas|cl[aá]usulas)\b"
    r"|\b(?:liste|listar|relacione|enumere|levante)\s+(?:tod[ao]s\s+)?(?:as?\s+|os?\s+)?(?:cl[aá]usulas|artigos|dispositivos|trechos|men[cç][oõ]es|ocorr[eê]ncias|passagens)\b"
    r"|\bquantas\s+vezes\b|\bonde\s+(?:mais\s+)?(?:aparece|aparecem|[eé]\s+mencionad)",
    re.IGNORECASE,
)

# Palavras do pedido, não do tema. Já sem acento e minúsculas.
_PALAVRAS_DO_PEDIDO = {
    "todas", "todos", "toda", "todo", "cada", "liste", "listar", "lista", "relacione", "enumere", "levante",
    "quais", "qual", "clausula", "clausulas", "artigo", "artigos", "dispositivo", "dispositivos", "trecho", "trechos",
    "passagem", "passagens", "mencao", "mencoes", "mencionam", "menciona", "mencionado", "mencionada", "mencionados",
    "ocorrencia", "ocorrencias", "referencia", "referencias", "item", "itens", "paragrafo", "paragrafos", "secao",
    "secoes", "parte", "partes", "ponto", "pontos", "disposicao", "disposicoes", "documento", "documentos",
    "arquivo", "arquivos", "acervo", "auditoria", "excecao", "exaustiva", "exaustivamente", "exaustivo", "varredura",
    "varra", "varre", "completa", "completo", "aparece", "aparecem", "tratam", "trata", "tratem", "falam", "fala",
    "versam", "versa", "dizem", "relativas", "relativos", "relativa", "relativo", "referentes", "referente", "sobre",
    "acerca", "respeito", "existentes", "existente", "encontre", "encontrar", "mostre", "busque", "procure",
    "vezes", "vez", "onde", "ha", "desta", "nesta", "deste", "neste", "contem", "contenham", "citam", "cita",
    "quantas", "quantos", "sem", "estabelecem", "preveem", "prevem", "previstas", "previstos", "dispoem",
    "regulam", "disciplinam", "tema", "assunto", "temas", "assuntos", "tudo", "que", "nos", "nas", "no", "na",
}

# Palavra que nomeia o TIPO do documento ("no edital", "do contrato"): restringe a
# varredura aos documentos desse tipo e não entra no tema — "as cláusulas do
# contrato sobre garantia" não exige a palavra "contrato" dentro da cláusula.
TIPO_POR_PALAVRA = {
    "edital": "edital", "editais": "edital", "contrato": "contrato", "contratos": "contrato",
    "resolucao": "resolucao", "resolucoes": "resolucao", "lei": "lei", "leis": "lei", "decreto": "decreto",
    "decretos": "decreto", "portaria": "portaria", "portarias": "portaria",
    "relatorio": "relatorio_auditoria", "relatorios": "relatorio_auditoria",
}

_COORDENACAO = {"e", "ou"}
# As stopwords da pergunta do REC-2 (mesmas palavras sem conteúdo).
_PALAVRA_MINIMA = 3


def pede_completude(pergunta: str) -> bool:
    return bool(_RE_PEDE_COMPLETUDE.search(pergunta or ""))


@dataclass
class Tema:
    """
    O que procurar: uma lista de expressões alternativas; cada expressão é um
    conjunto de radicais que precisam estar todos na unidade.
    """
    expressoes: List[List[str]] = field(default_factory=list)   # radicais
    palavras: List[List[str]] = field(default_factory=list)     # como a pergunta escreveu
    tipos: List[str] = field(default_factory=list)              # tipos de documento citados ("edital")
    # Normas citadas na pergunta ("Lei nº 14.133/2021"): casam pela IDENTIDADE da
    # norma (`vigencia.mesma_norma`), não pelas palavras — "Lei 14.133" e "Lei nº
    # 14.133, de 1º de abril de 2021" são a mesma.
    normas: List[List[str]] = field(default_factory=list)
    citacoes: List[str] = field(default_factory=list)

    @property
    def vazio(self) -> bool:
        return not any(self.expressoes) and not self.normas

    def descrever(self) -> str:
        if self.vazio:
            return "todos os dispositivos"
        partes = ["\"" + " ".join(p) + "\"" for p in self.palavras if p] + [f"\"{c}\"" for c in self.citacoes]
        return " ou ".join(partes)

    def como_dict(self) -> Dict[str, Any]:
        return {"expressoes": [list(e) for e in self.expressoes], "palavras": [list(p) for p in self.palavras],
                "tipos": list(self.tipos), "normas": [list(n) for n in self.normas], "citacoes": list(self.citacoes)}

    @classmethod
    def de_dict(cls, d: Optional[Dict[str, Any]]) -> "Tema":
        d = d or {}
        return cls([list(e) for e in d.get("expressoes") or []], [list(p) for p in d.get("palavras") or []],
                   list(d.get("tipos") or []), [list(n) for n in d.get("normas") or []], list(d.get("citacoes") or []))


def tema_da_pergunta(pergunta: str, ignorar: Collection[str] = ()) -> Tema:
    """
    O tema da pergunta, sem as palavras do pedido, sem as stopwords e sem
    `ignorar` (as palavras do nome de um arquivo citado: "contrato 045/2024"
    diz QUAL documento, não do que se trata).
    """
    from data_processing.vector_ops import _STOPWORDS_PERGUNTA
    from data_processing.vigencia import normas_no_texto

    descartar = set(_PALAVRAS_DO_PEDIDO) | set(_STOPWORDS_PERGUNTA) | {sem_acento(p) for p in ignorar}
    texto = pergunta or ""
    normas: List[List[str]] = []
    citacoes: List[str] = []
    # A norma citada sai do texto antes das palavras: "Lei" nela não é o tipo do
    # documento a varrer, e o número dela não é palavra.
    for ini, fim, chave in sorted(normas_no_texto(texto), reverse=True):
        citacao = re.sub(r"\s+", " ", texto[ini:fim]).strip()
        if re.search(r"\d{3}|NBC", citacao) and list(chave) not in normas:
            normas.insert(0, list(chave))
            citacoes.insert(0, citacao)
            texto = texto[:ini] + " , " + texto[fim:]
    expressoes: List[List[str]] = [[]]
    escritas: List[List[str]] = [[]]
    tipos: List[str] = []
    for original in re.findall(r"[^\W_]+|,", texto):
        tok = sem_acento(original)
        if tok == "," or tok in _COORDENACAO:
            if expressoes[-1]:
                expressoes.append([])
                escritas.append([])
            continue
        if tok in TIPO_POR_PALAVRA:
            if TIPO_POR_PALAVRA[tok] not in tipos:
                tipos.append(TIPO_POR_PALAVRA[tok])
            continue
        if tok in descartar or len(tok) < _PALAVRA_MINIMA or tok.isdigit():
            continue
        r = radical(tok)
        if r not in expressoes[-1]:
            expressoes[-1].append(r)
            escritas[-1].append(original.lower())
    pares = [(e, p) for e, p in zip(expressoes, escritas) if e]
    if normas:
        # "onde aparece a Lei nº 14.133/2021?": o tema É a norma; palavras soltas
        # que sobrarem ("aplicação") só restringiriam a busca pela citação.
        pares = []
    return Tema([e for e, _ in pares], [p for _, p in pares], tipos, normas, citacoes)


# Frase dentro da unidade: o que o achado mostra e o que o leitor destaca.
MAX_CARACTERES_TRECHO = 420


def _casa(radicais_da_unidade: set, tema: Tema) -> Optional[List[str]]:
    """Os radicais do tema achados na unidade (da primeira expressão que casa inteira), ou None."""
    for expressao in tema.expressoes:
        if expressao and all(r in radicais_da_unidade for r in expressao):
            return expressao
    return None


def _trecho_da_ocorrencia(texto: str, radicais: Sequence[str]) -> Tuple[str, List[str]]:
    """As frases da unidade que contêm os radicais (até o limite) e as palavras que casaram."""
    alvo = set(radicais)
    escolhidas, termos = [], []
    for frase in frases(texto):
        # A palavra como o documento a escreve ("fiscalização"), e não a normalizada (tela, 22/11/2026).
        achadas = [m.group(0).lower() for m in re.finditer(r"[^\W_]+", frase) if radical(m.group(0)) in alvo]
        if achadas:
            escolhidas.append(frase)
            termos.extend(w for w in achadas if w not in termos)
    trecho = " ".join(escolhidas) or texto
    if len(trecho) > MAX_CARACTERES_TRECHO:
        # A frase com o termo pode ser longa: corta em volta da primeira ocorrência.
        m = next((m for m in re.finditer(r"[^\W_]+", trecho) if radical(m.group(0)) in alvo), None)
        ini = max(0, (m.start() if m else 0) - MAX_CARACTERES_TRECHO // 3)
        trecho = trecho[ini: ini + MAX_CARACTERES_TRECHO]
        trecho = trecho[trecho.find(" ") + 1:] if ini else trecho
        trecho = trecho[: trecho.rfind(" ")] if len(trecho) == MAX_CARACTERES_TRECHO else trecho
    return trecho.strip(), termos


def _norma_citada(texto: str, tema: Tema) -> Optional[Tuple[str, List[str]]]:
    """(frase com a citação, [citação como está no texto]) se a unidade cita uma norma do tema."""
    from data_processing.vigencia import mesma_norma, normas_no_texto

    for frase in frases(texto):
        for ini, fim, chave in normas_no_texto(frase):
            if any(mesma_norma(chave, tuple(n)) for n in tema.normas):
                return frase[:MAX_CARACTERES_TRECHO], [re.sub(r"\s+", " ", frase[ini:fim]).strip()]
    return None


@dataclass
class Ocorrencia:
    unidade: Unidade
    trecho: str
    termos: List[str]


@dataclass
class Varredura:
    """O resultado da varredura, como vai para o parecer e para o dossiê."""
    tema: Tema
    documentos: List[Dict[str, Any]]                 # {"arquivo", "unidades", "paginas"}
    ocorrencias: List[Ocorrencia]
    nao_varridos: List[Dict[str, str]] = field(default_factory=list)   # {"arquivo", "motivo"}
    restricao: str = ""

    @property
    def unidades_avaliadas(self) -> int:
        return sum(d["unidades"] for d in self.documentos)

    @property
    def sem_ocorrencia(self) -> List[str]:
        com = {o.unidade.arquivo for o in self.ocorrencias}
        return [d["arquivo"] for d in self.documentos if d["arquivo"] not in com]


def varrer(
    unidades_por_arquivo: Dict[str, List[Unidade]],
    tema: Tema,
    nao_varridos: Optional[List[Dict[str, str]]] = None,
    restricao: str = "",
) -> Varredura:
    """Lê TODA unidade de todo arquivo dado e devolve as que tratam do tema (todas, se o tema é vazio)."""
    documentos, ocorrencias = [], []
    for arquivo in sorted(unidades_por_arquivo):
        unidades = unidades_por_arquivo[arquivo]
        paginas = sorted({p for u in unidades for p in (u.paginas or [u.pagina])})
        documentos.append({"arquivo": arquivo, "unidades": len(unidades), "paginas": len(paginas)})
        for u in unidades:
            if tema.vazio:
                ocorrencias.append(Ocorrencia(u, u.texto[:MAX_CARACTERES_TRECHO], []))
                continue
            citada = _norma_citada(u.texto, tema) if tema.normas else None
            if citada is not None:
                ocorrencias.append(Ocorrencia(u, *citada))
                continue
            casou = _casa({radical(w) for w in palavras(u.texto)}, tema)
            if casou is not None:
                trecho, termos = _trecho_da_ocorrencia(u.texto, casou)
                ocorrencias.append(Ocorrencia(u, trecho, termos))
    return Varredura(tema, documentos, ocorrencias, list(nao_varridos or []), restricao)


def restringir_por_tipo(
    arquivos: Sequence[str], tema: Tema, tipo_de: Dict[str, str],
) -> Tuple[List[str], str]:
    """
    Os arquivos dos tipos que a pergunta cita ("no edital"). Se nenhum arquivo
    da auditoria é desse tipo, a restrição não vale (e o parecer diz isso).
    """
    if not tema.tipos:
        return list(arquivos), ""
    dos_tipos = [a for a in arquivos if tipo_de.get(a) in tema.tipos]
    nomes = ", ".join(tema.tipos)
    if not dos_tipos:
        return list(arquivos), f"a pergunta cita {nomes}, mas nenhum documento da auditoria é desse tipo; todos foram varridos"
    return dos_tipos, f"só os documentos do tipo citado na pergunta ({nomes})"
