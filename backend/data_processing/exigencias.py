"""
Ceticismo ativo / deteccao de ausencia (diferencial #5, a metade que faltava):
o que a norma (ou o documento-modelo) EXIGE e nao esta evidenciado no
documento examinado -- nao so responder ao que foi perguntado.

A fatia deterministica de 18/11 (`ceticismo.py`) ja aponta a norma citada no
fundamento e ausente do acervo. Aqui o achado e outro: a exigencia que existe,
esta no documento de referencia, e que nada no documento examinado mostra ter
sido cumprida. Um RAG generico nunca diz isso: ele so responde ao que foi
perguntado, e a ausencia de algo nao e recuperavel por similaridade.

Divisao de trabalho (PROJECT_CONTEXT §7, 21/11/2026):
- a LISTA de exigencias e do codigo: toda frase deontica ("deve", "devera",
  "obriga-se", "sera exigida", "nao serao aceitos"...) dos documentos de
  REFERENCIA da auditoria (`papeis.py`), varrida inteira como no #1, sem
  depender de o modelo lembrar de nenhuma. Texto repetido em varios artigos (o
  edital repete a clausula de fiscalizacao em 20) vira uma exigencia so;
- o JULGAMENTO de cada exigencia ("o examinado evidencia isto?") e do modelo,
  numa unica chamada com saida restrita ao esquema (uma avaliacao por id);
- a CONFERENCIA do julgamento e do codigo: "evidenciada" so vale com um trecho
  localizado literalmente num documento EXAMINADO; sem isso, a exigencia fica
  como nao evidenciada, e o parecer diz por que.

Este modulo e puro (sem indice nem LLM): quem localiza trechos e monta o prompt
e `ai_engine/analises.py`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from data_processing.completude import Tema, _casa
from data_processing.unidades import Unidade, frases, palavras, radical, sem_acento

# O pedido: conformidade do examinado com a referência, ou o que falta nele.
_RE_PEDE_EXIGENCIAS = re.compile(
    r"\b(?:atende|atendem|cumpre|cumprem|observa|observam|respeita|respeitam|segue|seguem|obedece|obedecem)\b"
    r"[^?]{0,60}?\b(?:[àa]s?\s+)?(?:exig[eê]ncias?|requisitos?|obriga[cç][oõ]es|regras?|modelo|edital|norma|resolu[cç][aã]o|termo)"
    r"|\bexig[eê]ncias?\b[^?]{0,80}?\b(?:n[aã]o\s+(?:est[aã]o?|s[aã]o|foram|consta|constam|evidenciad)|ausentes?|faltam|faltando|atendid|cumprid|evidenciad)"
    r"|\b(?:o\s+que|quais?)\b[^?]{0,40}\b(?:exige|exigem|requer|requerem|obriga|determina|determinam)\b[^?]{0,80}\b(?:n[aã]o|falta|ausente)"
    r"|\b(?:conformidade|ader[eê]ncia)\s+(?:d[oa]s?\s+)?[^?]{0,60}?\b(?:com|a[os]?|[àa]s?)\b"
    r"|\bo\s+que\s+(?:falta|est[aá]\s+faltando)\b"
    r"|\b(?:lacunas?|aus[eê]ncias?)\s+(?:d[oa]s?\s+|n[oa]s?\s+|em\s+rela[cç][aã]o)",
    re.IGNORECASE,
)

# Frase que obriga, proíbe ou fixa condição. Sem acento e minúscula (casada sobre `sem_acento`).
_RE_DEONTICO = re.compile(
    r"\b(?:"
    r"dever(?:a|ao|ao)?|deve|devem|devera|deverao|"
    r"obriga-se|obrigam-se|obrigar-se-a|"
    r"ser(?:a|ao)\s+(?:exigid|obrigatori|comprovad|apresentad|observad|mantid|vedad|assegurad|designad|"
    r"submetid|aplicad|executad|prestad|pag|emitid|assinad|datad|registrad|entregue|exercid)|"
    r"(?:e|sao)\s+(?:obrigatori|vedad|exigid|proibid|necessari)|"
    r"fica(?:m)?\s+(?:obrigad|vedad|proibid)|"
    r"nao\s+ser(?:a|ao)\s+(?:aceit|admitid|permitid)|"
    r"vedad[oa]s?|exige-se|exigir(?:a|ao)|compet(?:e|ira)|cabe(?:ra)?\s+a[o]?|sujeitar(?:a|ao)|"
    r"ser(?:a|ao)\s+de\s+\d"
    r")",
)

# Palavras do pedido de conformidade: não fazem parte do tema das exigências.
_PALAVRAS_DO_PEDIDO = {
    "atende", "atendem", "cumpre", "cumprem", "observa", "observam", "respeita", "respeitam", "segue", "seguem",
    "obedece", "obedecem", "exigencia", "exigencias", "requisito", "requisitos", "obrigacoes", "regras", "regra",
    "modelo", "termo", "conformidade", "aderencia", "lacuna", "lacunas", "ausencia", "ausencias", "falta", "faltam",
    "faltando", "exige", "exigem", "requer", "requerem", "obriga", "determina", "determinam", "evidenciada",
    "evidenciadas", "evidenciado", "evidenciados", "atendidas", "atendida", "cumpridas", "cumprida", "ausentes",
    "ausente", "estao", "foram", "constam", "relacao", "verifique", "verificar", "confira", "conferir", "aponte",
    "apontar", "todas", "todos", "quais", "qual", "padrao", "norma", "normas", "documento", "documentos",
}

# Uma chamada só, com uma avaliação por exigência: acima disso o 7B começa a
# pular itens e a resposta passa do teto de tokens. As que não couberem ficam
# listadas como não verificadas, nunca omitidas.
MAX_EXIGENCIAS = 8
SITUACOES_MODELO = ("EVIDENCIADA", "NAO_EVIDENCIADA", "NAO_APLICAVEL")
MAX_CARACTERES_EXIGENCIA = 420


def pede_exigencias(pergunta: str) -> bool:
    return bool(_RE_PEDE_EXIGENCIAS.search(pergunta or ""))


def e_deontica(frase: str) -> bool:
    return bool(_RE_DEONTICO.search(sem_acento(frase)))


@dataclass
class Exigencia:
    id: str                        # "E1", "E2"...: o que o modelo usa para responder
    unidade: Unidade
    texto: str                     # a(s) frase(s) deôntica(s) da unidade
    repeticoes: List[str] = field(default_factory=list)   # rótulos das unidades com o mesmo texto

    def como_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "arquivo": self.unidade.arquivo, "pagina": self.unidade.pagina,
                "paginas": list(self.unidade.paginas), "rotulo": self.unidade.rotulo, "texto": self.texto,
                "repeticoes": list(self.repeticoes), "unidade": self.unidade.como_dict(),
                "texto_marcado": self.unidade.texto_marcado}

    @classmethod
    def de_dict(cls, d: Dict[str, Any]) -> "Exigencia":
        u = d.get("unidade") or {}
        unidade = Unidade(arquivo=u.get("arquivo") or d.get("arquivo") or "", pagina=int(u.get("pagina") or d.get("pagina") or 1),
                          texto=u.get("texto") or d.get("texto") or "", ordem=int(u.get("ordem") or 0),
                          paginas=list(u.get("paginas") or d.get("paginas") or []), rotulo=u.get("rotulo") or d.get("rotulo") or "",
                          texto_marcado=d.get("texto_marcado") or "")
        return cls(str(d.get("id") or ""), unidade, str(d.get("texto") or ""), list(d.get("repeticoes") or []))


def _assinatura(texto: str) -> str:
    """O texto sem números nem pontuação: "Art. 7º A fiscalização..." e "Art. 8º A fiscalização..." são o mesmo."""
    return " ".join(w for w in palavras(texto) if not w.isdigit() and w not in {"o", "art", "artigo"})


def _sem_rotulo(texto: str, rotulo: str) -> str:
    return texto[len(rotulo):].strip() if rotulo and texto.startswith(rotulo) else texto


def _sem_titulo(frase: str, u: Unidade) -> str:
    """A frase sem o título da seção que a precede na unidade ("1. OPINIÃO O relatório deve...")."""
    primeira = u.texto_marcado.split("\n")
    titulo = next((ln.strip() for ln in primeira if ln.strip() and not ln.startswith("--- [Documento:")), "")
    if titulo and titulo != frase and frase.startswith(titulo) and titulo.upper() == titulo:
        return frase[len(titulo):].strip() or frase
    return frase


def levantar_exigencias(
    unidades_por_arquivo: Dict[str, List[Unidade]],
    tema: Optional[Tema] = None,
) -> List[Exigencia]:
    """
    Todas as exigências dos documentos de referência, na ordem do documento:
    uma por frase deôntica (a seção "Base para opinião" do modelo exige duas
    coisas em duas frases, e são duas exigências), sem repetição. Com `tema`,
    só as das unidades que tratam dele.
    """
    exigencias: List[Exigencia] = []
    por_assinatura: Dict[str, Exigencia] = {}
    for arquivo in sorted(unidades_por_arquivo):
        for u in unidades_por_arquivo[arquivo]:
            deonticas = [f for f in frases(u.texto) if e_deontica(f)]
            if not deonticas:
                continue
            if tema is not None and not tema.vazio and _casa({radical(w) for w in palavras(u.texto)}, tema) is None:
                continue
            for frase in deonticas:
                texto = _sem_titulo(frase, u)
                chave = f"{arquivo}|{_assinatura(_sem_rotulo(texto, u.rotulo))}"
                if chave in por_assinatura:
                    por_assinatura[chave].repeticoes.append(u.rotulo)
                    continue
                if len(texto) > MAX_CARACTERES_EXIGENCIA:
                    texto = texto[:MAX_CARACTERES_EXIGENCIA].rsplit(" ", 1)[0] + "…"
                e = Exigencia(id="", unidade=u, texto=texto)
                por_assinatura[chave] = e
                exigencias.append(e)
    for i, e in enumerate(exigencias, start=1):
        e.id = f"E{i}"
    return exigencias


def tema_das_exigencias(pergunta: str, ignorar: Sequence[str] = ()) -> Tema:
    """O tema da pergunta de conformidade, sem as palavras do pedido ("atende às exigências")."""
    from data_processing.completude import tema_da_pergunta

    return tema_da_pergunta(pergunta, list(ignorar) + sorted(_PALAVRAS_DO_PEDIDO))


def esquema_avaliacoes(ids: Sequence[str]) -> Dict[str, Any]:
    """A lista de avaliações que o modelo preenche: uma por exigência, pelo id."""
    return {
        "type": "array",
        "maxItems": max(1, len(ids)),
        "items": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "enum": list(ids) or ["E1"]},
                "situacao": {"type": "string", "enum": list(SITUACOES_MODELO)},
                "arquivo": {"type": "string"},
                "pagina": {"type": "integer"},
                "trecho_citado": {"type": "string"},
                "justificativa": {"type": "string"},
            },
            "required": ["id", "situacao", "arquivo", "pagina", "trecho_citado", "justificativa"],
        },
    }


def avaliacoes_do_modelo(bruto: Any) -> Dict[str, Dict[str, Any]]:
    """{id: avaliação} do JSON do modelo; a primeira de cada id vale, e lixo é ignorado."""
    saida: Dict[str, Dict[str, Any]] = {}
    for item in bruto if isinstance(bruto, list) else []:
        if not isinstance(item, dict):
            continue
        eid = str(item.get("id") or "").strip().upper()
        if not eid or eid in saida:
            continue
        situacao = str(item.get("situacao") or "").strip().upper()
        try:
            pagina = int(item.get("pagina") or 0)
        except (TypeError, ValueError):
            pagina = 0
        saida[eid] = {
            "situacao": situacao if situacao in SITUACOES_MODELO else "",
            "arquivo": str(item.get("arquivo") or ""), "pagina": pagina,
            "trecho_citado": str(item.get("trecho_citado") or ""),
            "justificativa": str(item.get("justificativa") or "").strip(),
        }
    return saida
