"""
Reconciliacao em lote (diferencial #4): a regra do documento aplicada a TODAS
as linhas de uma planilha de uma vez, e um documento comparado ao
documento-modelo secao a secao.

Um chat generico responde uma pergunta por vez e faz a conta "de cabeca" --
exatamente o que o Brain-Docs nao aceita (LLM nao e confiavel para aritmetica,
§1). Aqui o modelo nao calcula nem decide divergencia nenhuma:

Planilha x documento
- as REGRAS sao extraidas do texto do documento por codigo, de um catalogo
  fechado e tipado (valor global, quantidade e valor das parcelas, fim da
  vigencia, valor maximo por item), cada uma com a frase de onde saiu -- e e essa
  frase que o leitor de PDF destaca. A pergunta pode acrescentar um limite
  ("pagamentos acima de R$ 50.000,00") e o sistema sempre confere duplicidade
  do identificador (nota fiscal), dizendo que essa regra e dele;
- as colunas (valor, data, identificador, contrato) sao reconhecidas pelo nome
  e pelo conteudo, e o parecer diz qual coluna foi usada para que;
- cada regra e aplicada a cada linha, com pandas; a divergencia diz a linha da
  planilha (a do arquivo, contando o cabecalho), o identificador e o valor.

Documento x documento-modelo
- os dois documentos sao cortados em secoes (clausula, capitulo, secao
  numerada) e as secoes sao pareadas pelo titulo, sem o ordinal ("CLAUSULA
  QUINTA - DA GARANTIA" e "CLAUSULA SEXTA - DA GARANTIA" sao a mesma);
- secao do modelo sem par no examinado e AUSENTE; secao so do examinado e
  ADICIONAL; o par fora da ordem do modelo e dito; e, num par, os numeros do
  modelo (percentuais, prazos, valores) que o examinado nao traz sao DIVERGENCIA.
  A semelhanca do texto vai para o parecer como informacao, nao como achado: um
  modelo prescritivo ("o relatorio deve declarar...") e o relatorio que o segue
  nunca tem o mesmo texto -- o conteudo prescrito e conferido pelo #5.

Modulo puro: recebe unidades (`unidades.py`) e DataFrames; quem le o indice,
monta o prompt e localiza trechos e `ai_engine/analises.py`.
"""

from __future__ import annotations

import difflib
import math
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

from data_processing.unidades import Unidade, frases, palavras, sem_acento

# ======================================================================
# Pedido
# ======================================================================

_OBJETOS_DE_LOTE = (r"pagamentos?|lan[cç]amentos?|linhas?|registros?|notas?(?:\s+fiscais)?|despesas?|parcelas?|"
                    r"itens|empenhos?|faturas?|transa[cç][oõ]es|movimenta[cç][oõ]es")
_RE_PEDE_RECONCILIACAO = re.compile(
    r"\breconcili"
    r"|\bem\s+lote\b"
    r"|\b(?:confira|confronte|verifique|cheque|compare|cruze|valide|audite|analise)\b[^?]{0,80}?\b(?:tod[oa]s|cada|a\s+planilha|as\s+linhas)\b[^?]{0,60}?\b(?:" + _OBJETOS_DE_LOTE + r"|planilha)"
    r"|\b(?:tod[oa]s|cada)\s+(?:os\s+|as\s+|o\s+|a\s+)?(?:" + _OBJETOS_DE_LOTE + r")\b[^?]{0,100}?\b(?:contra|conforme|de\s+acordo|frente|em\s+rela[cç][aã]o|com\s+[oa]s?\b|respeita|atende|obedece|diverg)"
    r"|\b(?:" + _OBJETOS_DE_LOTE + r")\b[^?]{0,60}?\b(?:divergem|divergentes?|irregulares?|fora\s+d[oa])\b"
    r"|\b(?:soma(?:t[oó]rio)?|total(?:\s+pago)?|valor(?:es)?(?:_pago)?|planilha|" + _OBJETOS_DE_LOTE + r")\b[^?]{0,120}?"
    r"\b(?:ultrapass\w*|exced\w*|supera\w*|respeita\w*|bate[mr]?|acima\s+d[oa]|dentro\s+d[oa]|fora\s+d[oa])\b[^?]{0,80}?"
    r"\b(?:valor\s+global|limite|teto|vig[eê]ncia|parcelas?|contrato|previst[oa]|estabelecid[oa])\b",
    re.IGNORECASE,
)
_RE_PEDE_COMPARACAO = re.compile(
    r"\bcompar(?:e|ar|a|ando)\b|\bconfront(?:e|ar|a)\b|\bse[cç][aã]o\s+(?:a|por)\s+se[cç][aã]o\b"
    r"|\bsegue\s+(?:a\s+estrutura\s+d[oa]\s+)?(?:o\s+)?(?:modelo|padr[aã]o)\b|\bdiferen[cç]as?\s+entre\b"
    r"|\bdiverg[eê]ncias?\s+entre\b|\bcontra\s+o\s+(?:modelo|padr[aã]o|documento[- ]modelo)\b"
    r"|\bem\s+rela[cç][aã]o\s+ao\s+(?:modelo|padr[aã]o)\b|\b(?:estrutura|se[cç][oõ]es)\s+d[oa]\s+modelo\b",
    re.IGNORECASE,
)


def pede_reconciliacao(pergunta: str) -> bool:
    return bool(_RE_PEDE_RECONCILIACAO.search(pergunta or ""))


def pede_comparacao(pergunta: str) -> bool:
    return bool(_RE_PEDE_COMPARACAO.search(pergunta or ""))


# ======================================================================
# Números brasileiros
# ======================================================================


def valor_br(texto: Any) -> Optional[float]:
    """'R$ 41.416,67', '41416.67', 41416.67 -> 41416.67; None se não for número."""
    if texto is None:
        return None
    if isinstance(texto, (int, float)) and not isinstance(texto, bool):
        return None if (isinstance(texto, float) and math.isnan(texto)) else float(texto)
    s = re.sub(r"[R$\s]", "", str(texto))
    if not s:
        return None
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|-?\d+,\d+", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", s):
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def reais(v: Optional[float]) -> str:
    if v is None:
        return "—"
    inteiro, centavos = f"{abs(v):,.2f}".split(".")
    return f"{'-' if v < 0 else ''}R$ {inteiro.replace(',', '.')},{centavos}"


def data_br(texto: Any) -> Optional[date]:
    """'15/01/2026', '2026-01-15', Timestamp -> date; None se não for data."""
    if texto is None:
        return None
    if hasattr(texto, "date") and callable(texto.date) and not isinstance(texto, str):
        try:
            return texto.date()
        except Exception:
            return None
    s = str(texto).strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    try:
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return None


def data_texto(d: Any) -> str:
    if not d:
        return "—"
    if isinstance(d, str):
        parsed = data_br(d)
        return parsed.strftime("%d/%m/%Y") if parsed else d
    return d.strftime("%d/%m/%Y")


# ======================================================================
# Regras do documento
# ======================================================================

TIPOS_REGRA = ("LIMITE_TOTAL", "QUANTIDADE_MAXIMA", "VALOR_DA_PARCELA", "VALOR_MAXIMO", "DATA_FINAL", "DATA_INICIAL", "DUPLICIDADE")

_DINHEIRO = r"R\$\s*(\d{1,3}(?:\.\d{3})*(?:,\d{2})?|\d+(?:,\d{2})?)"
_RE_VALOR_GLOBAL = re.compile(r"\bvalor\s+(?:global|total)\b.{0,140}?" + _DINHEIRO, re.IGNORECASE | re.DOTALL)
_RE_PARCELAS = re.compile(r"\b(\d{1,3})\s*(?:\([^)]{2,40}\)\s*)?parcelas?\b([^.;]{0,50})", re.IGNORECASE)
_RE_VALOR_PARCELA = re.compile(r"\bparcelas?\s+(?:mensais\s+)?(?:iguais\s+)?(?:de|no\s+valor\s+de)\s+" + _DINHEIRO, re.IGNORECASE)
_RE_VALOR_MAXIMO_DOC = re.compile(
    r"\b(?:(?:n[ãa]o|nenhum[a]?\s+[^.;]{0,40}?)\s+poder[áa]\s+(?:exceder|ultrapassar|superar)|limitad[oa]s?\s+a|"
    r"at[ée]\s+o\s+limite\s+de|valor\s+m[áa]ximo\s+(?:de|por))\s+(?:[^R]{0,30})?" + _DINHEIRO, re.IGNORECASE)
_RE_INICIO_DOC = re.compile(r"\b(?:a\s+partir\s+de|com\s+in[íi]cio\s+em|vig[êe]ncia\s+(?:de|a\s+partir\s+de))\s+(\d{1,2}/\d{1,2}/\d{4})", re.IGNORECASE)

_RE_VALOR_MAXIMO_PERGUNTA = re.compile(
    r"\b(?:acima\s+de|superior(?:es)?\s+a|maior(?:es)?\s+(?:que|do\s+que)|mais\s+de|que\s+passe[mn]?\s+de|excede[mn]?)\s+" + _DINHEIRO,
    re.IGNORECASE)
_RE_DATA_FINAL_PERGUNTA = re.compile(r"\b(?:ap[óo]s|depois\s+de|posteriores?\s+a)\s+(\d{1,2}/\d{1,2}/\d{4})", re.IGNORECASE)


@dataclass
class Regra:
    id: str
    tipo: str
    parametro: Any                   # float (R$), int (quantidade) ou "AAAA-MM-DD"
    descricao: str
    origem: str                      # "documento" | "pergunta" | "sistema"
    arquivo: Optional[str] = None
    pagina: Optional[int] = None
    rotulo: str = ""
    trecho: str = ""                 # a frase do documento de onde a regra saiu
    texto_marcado: str = ""          # a unidade, para localizar a frase na página

    def como_dict(self) -> Dict[str, Any]:
        return {k: getattr(self, k) for k in ("id", "tipo", "parametro", "descricao", "origem", "arquivo",
                                               "pagina", "rotulo", "trecho", "texto_marcado")}

    @classmethod
    def de_dict(cls, d: Dict[str, Any]) -> "Regra":
        return cls(id=str(d.get("id") or ""), tipo=str(d.get("tipo") or ""), parametro=d.get("parametro"),
                   descricao=str(d.get("descricao") or ""), origem=str(d.get("origem") or "documento"),
                   arquivo=d.get("arquivo"), pagina=d.get("pagina"), rotulo=str(d.get("rotulo") or ""),
                   trecho=str(d.get("trecho") or ""), texto_marcado=str(d.get("texto_marcado") or ""))


def _regra_do_documento(tipo, parametro, descricao, u: Unidade, frase: str) -> Regra:
    return Regra("", tipo, parametro, descricao, "documento", u.arquivo, u.pagina, u.rotulo, frase, u.texto_marcado)


def regras_do_documento(unidades: Sequence[Unidade]) -> List[Regra]:
    """O catálogo fechado aplicado ao texto do documento: só o que está escrito vira regra."""
    from data_processing.metadata_extractor import RE_VIGENCIA_ATE, parse_data

    regras: List[Regra] = []
    global_: Optional[Tuple[float, Unidade, str]] = None
    parcelas: Optional[Tuple[int, bool, Unidade, str]] = None
    vistos = set()

    def add(regra: Regra):
        chave = (regra.tipo, str(regra.parametro))
        if chave not in vistos:
            vistos.add(chave)
            regras.append(regra)

    for u in unidades:
        for frase in frases(u.texto):
            m = _RE_VALOR_GLOBAL.search(frase)
            if m and global_ is None:
                v = valor_br(m.group(1))
                if v:
                    global_ = (v, u, frase)
                    add(_regra_do_documento("LIMITE_TOTAL", v, f"valor global de {reais(v)}: a soma dos pagamentos não pode passar dele", u, frase))
            m = _RE_PARCELAS.search(frase)
            if m and parcelas is None and int(m.group(1)) > 0:
                n = int(m.group(1))
                iguais = bool(re.search(r"\biguai?s\b", sem_acento(m.group(2))))
                parcelas = (n, iguais, u, frase)
                add(_regra_do_documento("QUANTIDADE_MAXIMA", n, f"pagamento em {n} parcelas: não pode haver mais de {n} pagamentos", u, frase))
            m = _RE_VALOR_PARCELA.search(frase)
            if m:
                v = valor_br(m.group(1))
                if v:
                    add(_regra_do_documento("VALOR_DA_PARCELA", round(v, 2), f"parcela de {reais(v)}", u, frase))
            m = _RE_VALOR_MAXIMO_DOC.search(frase)
            if m:
                v = valor_br(m.group(1))
                if v:
                    add(_regra_do_documento("VALOR_MAXIMO", v, f"nenhum pagamento acima de {reais(v)}", u, frase))
            m = RE_VIGENCIA_ATE.search(frase)
            if m:
                iso = parse_data(m.group(1) or m.group(2) or "")
                if iso:
                    add(_regra_do_documento("DATA_FINAL", iso, f"vigência até {data_texto(date.fromisoformat(iso))}: nenhum pagamento depois", u, frase))
            m = _RE_INICIO_DOC.search(frase)
            if m:
                d = data_br(m.group(1))
                if d:
                    add(_regra_do_documento("DATA_INICIAL", d.isoformat(), f"vigência a partir de {data_texto(d)}: nenhum pagamento antes", u, frase))

    # "6 parcelas iguais" de um valor global: a parcela é a divisão (arredondada
    # ao centavo). A frase da regra é a das parcelas, que no contrato é a mesma do valor.
    if global_ and parcelas and parcelas[1] and not any(r.tipo == "VALOR_DA_PARCELA" for r in regras):
        v, n = global_[0], parcelas[0]
        add(_regra_do_documento("VALOR_DA_PARCELA", round(v / n, 2),
                                f"{n} parcelas iguais de {reais(v)}: cada pagamento de {reais(round(v / n, 2))} (± R$ 0,01 de arredondamento)",
                                parcelas[2], parcelas[3]))
    return regras


def regras_da_pergunta(pergunta: str) -> List[Regra]:
    regras = []
    m = _RE_VALOR_MAXIMO_PERGUNTA.search(pergunta or "")
    if m and valor_br(m.group(1)):
        v = valor_br(m.group(1))
        regras.append(Regra("", "VALOR_MAXIMO", v, f"pagamentos acima de {reais(v)} (limite dado na pergunta)", "pergunta"))
    m = _RE_DATA_FINAL_PERGUNTA.search(pergunta or "")
    if m and data_br(m.group(1)):
        d = data_br(m.group(1))
        regras.append(Regra("", "DATA_FINAL", d.isoformat(), f"pagamentos depois de {data_texto(d)} (data dada na pergunta)", "pergunta"))
    return regras


def numerar(regras: List[Regra]) -> List[Regra]:
    for i, r in enumerate(regras, start=1):
        r.id = f"R{i}"
    return regras


# ======================================================================
# Colunas da planilha
# ======================================================================

_NOMES = {
    "valor": r"valor|vlr|montante|quantia|pago|importe|total",
    "data": r"data|dt\b|dt_|vencimento|pagamento|emiss|compet",
    "id": r"nota|nf\b|nf_|nfe|documento|fatura|recibo|empenho|\bid\b|numero|n[uú]mero",
    "contrato": r"contrato",
}


def _nome_casa(coluna: str, papel: str) -> bool:
    return bool(re.search(_NOMES[papel], sem_acento(str(coluna)).replace(" ", "_")))


def _fracao(serie, conversor) -> float:
    valores = [v for v in serie.tolist() if not (isinstance(v, float) and math.isnan(v)) and str(v).strip()]
    if not valores:
        return 0.0
    return sum(conversor(v) is not None for v in valores) / len(valores)


def detectar_colunas(df) -> Dict[str, Optional[str]]:
    """Qual coluna é o valor, a data, o identificador e o contrato — pelo nome, confirmado pelo conteúdo."""
    colunas = list(df.columns)
    escolha: Dict[str, Optional[str]] = {"valor": None, "data": None, "id": None, "contrato": None}
    for c in colunas:
        if escolha["data"] is None and _nome_casa(c, "data") and _fracao(df[c], data_br) >= 0.8:
            escolha["data"] = c
    for c in colunas:
        if c == escolha["data"]:
            continue
        if escolha["valor"] is None and _nome_casa(c, "valor") and _fracao(df[c], valor_br) >= 0.8:
            escolha["valor"] = c
    for c in colunas:
        if c in (escolha["data"], escolha["valor"]):
            continue
        if escolha["contrato"] is None and _nome_casa(c, "contrato"):
            escolha["contrato"] = c
    for c in colunas:
        if c in escolha.values():
            continue
        if escolha["id"] is None and _nome_casa(c, "id"):
            escolha["id"] = c
    return escolha


def identificador_do_documento(unidades: Sequence[Unidade], arquivo: str = "") -> Optional[str]:
    """O número do documento ("045/2024") no título, para achar as linhas dele na planilha."""
    titulo = unidades[0].texto[:200] if unidades else ""
    m = re.search(r"\bn[ºo°.]\s*(\d{1,6}[/.-]\d{2,4})", titulo, re.IGNORECASE)
    if m:
        return m.group(1)
    m = re.search(r"(\d{1,6})[_-](\d{4})", arquivo)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def _partes_numero(texto: Any) -> Tuple[str, ...]:
    return tuple(p.lstrip("0") or "0" for p in re.findall(r"\d+", str(texto)))


def mesma_identificacao(a: Any, b: Any) -> bool:
    pa, pb = _partes_numero(a), _partes_numero(b)
    return bool(pa) and pa == pb


# ======================================================================
# Aplicação
# ======================================================================

TOLERANCIA_CENTAVO = 0.01 + 1e-9


@dataclass
class Linha:
    numero: int                    # a linha no ARQUIVO (cabeçalho = 1)
    identificador: str
    data: Optional[date]
    valor: Optional[float]

    def como_dict(self) -> Dict[str, Any]:
        return {"linha": self.numero, "id": self.identificador, "data": self.data.isoformat() if self.data else None,
                "valor": self.valor}

    def descrever(self) -> str:
        partes = [f"linha {self.numero}"]
        if self.identificador:
            partes.append(self.identificador)
        if self.data:
            partes.append(data_texto(self.data))
        if self.valor is not None:
            partes.append(reais(self.valor))
        return ", ".join(partes)


def _linhas(df, colunas: Dict[str, Optional[str]]) -> List[Linha]:
    n = len(df)
    ids = df[colunas["id"]].tolist() if colunas.get("id") else [None] * n
    datas = df[colunas["data"]].tolist() if colunas.get("data") else [None] * n
    valores = df[colunas["valor"]].tolist() if colunas.get("valor") else [None] * n
    saida = []
    for i in range(n):
        raw_id = ids[i]
        ident = "" if raw_id is None else str(raw_id).strip()
        if ident.lower() == "nan":
            ident = ""
        saida.append(Linha(
            numero=i + 2,
            identificador=ident,
            data=data_br(datas[i]) if datas[i] is not None else None,
            valor=valor_br(valores[i]) if valores[i] is not None else None,
        ))
    return saida


def _ordem_cronologica(linhas: List[Linha]) -> List[Linha]:
    return sorted(linhas, key=lambda l: (l.data or date.max, l.numero))


@dataclass
class Divergencia:
    regra: Regra
    linhas: List[Linha]
    resumo: str

    def como_dict(self) -> Dict[str, Any]:
        return {"regra": self.regra.id, "linhas": [l.como_dict() for l in self.linhas], "resumo": self.resumo}


MAX_LINHAS_NO_RESUMO = 20


def _resumir_linhas(linhas: Sequence[Linha], limite: int = MAX_LINHAS_NO_RESUMO) -> str:
    if len(linhas) <= limite:
        return "; ".join(l.descrever() for l in linhas)
    amostra = "; ".join(l.descrever() for l in linhas[:limite])
    return f"{amostra}; ... (+{len(linhas) - limite} linha(s) — total: {len(linhas)})"


def aplicar_regra(regra: Regra, linhas: List[Linha]) -> Tuple[Optional[Divergencia], Optional[str]]:
    """(divergência ou None, motivo de não ter aplicado ou None)."""
    com_valor = [l for l in linhas if l.valor is not None]
    com_data = [l for l in linhas if l.data is not None]
    t = regra.tipo
    if t in ("LIMITE_TOTAL", "VALOR_DA_PARCELA", "VALOR_MAXIMO") and not com_valor:
        return None, "a planilha não tem coluna de valor reconhecível"
    if t in ("DATA_FINAL", "DATA_INICIAL") and not com_data:
        return None, "a planilha não tem coluna de data reconhecível"
    if t == "DUPLICIDADE" and not any(l.identificador for l in linhas):
        return None, "a planilha não tem coluna de identificador (nota fiscal, documento) reconhecível"

    if t == "LIMITE_TOTAL":
        total = round(sum(l.valor for l in com_valor), 2)
        # Um centavo de arredondamento por pagamento: 6 parcelas de R$ 41.416,67
        # (R$ 248.500,00 ÷ 6, arredondado) somam R$ 248.500,02, e isso não é
        # pagamento a maior (achado do teste, 21/11/2026).
        folga = TOLERANCIA_CENTAVO * max(1, len(com_valor))
        if total <= regra.parametro + folga:
            return None, None
        acumulado, alem = 0.0, []
        for l in _ordem_cronologica(com_valor):
            acumulado += l.valor
            if acumulado > regra.parametro + folga:
                alem.append(l)
        return Divergencia(regra, alem, f"a soma dos {len(com_valor)} pagamentos é {reais(total)}, "
                                        f"{reais(total - regra.parametro)} acima do valor global de {reais(regra.parametro)}; "
                                        f"o limite é ultrapassado a partir da {alem[0].descrever() if alem else '—'}"), None
    if t == "QUANTIDADE_MAXIMA":
        if len(linhas) <= regra.parametro:
            return None, None
        alem = _ordem_cronologica(linhas)[int(regra.parametro):]
        return Divergencia(regra, alem, f"{len(linhas)} pagamentos para {regra.parametro} parcelas previstas; "
                                        f"excedente(s): {_resumir_linhas(alem)}"), None
    if t == "VALOR_DA_PARCELA":
        fora = [l for l in com_valor if abs(l.valor - regra.parametro) > TOLERANCIA_CENTAVO]
        if not fora:
            return None, None
        return Divergencia(regra, fora, f"{len(fora)} de {len(com_valor)} pagamentos com valor diferente da parcela de "
                                        f"{reais(regra.parametro)}: {_resumir_linhas(fora)}"), None
    if t == "VALOR_MAXIMO":
        fora = [l for l in com_valor if l.valor > regra.parametro + TOLERANCIA_CENTAVO]
        if not fora:
            return None, None
        return Divergencia(regra, fora, f"{len(fora)} pagamento(s) acima de {reais(regra.parametro)}: "
                                        f"{_resumir_linhas(fora)}"), None
    if t in ("DATA_FINAL", "DATA_INICIAL"):
        limite = date.fromisoformat(str(regra.parametro))
        fora = [l for l in com_data if (l.data > limite if t == "DATA_FINAL" else l.data < limite)]
        if not fora:
            return None, None
        quando = "depois de" if t == "DATA_FINAL" else "antes de"
        return Divergencia(regra, fora, f"{len(fora)} pagamento(s) {quando} {data_texto(limite)}: "
                                        f"{_resumir_linhas(fora)}"), None
    if t == "DUPLICIDADE":
        grupos: Dict[str, List[Linha]] = {}
        for l in linhas:
            if l.identificador:
                grupos.setdefault(sem_acento(l.identificador).strip(), []).append(l)
        repetidos = [g for g in grupos.values() if len(g) > 1]
        if not repetidos:
            return None, None
        alem = [l for g in repetidos for l in g]
        amostra_g = repetidos[:MAX_LINHAS_NO_RESUMO]
        texto_dup = "; ".join(
            f"{g[0].identificador} nas linhas {', '.join(str(l.numero) for l in g)}" for g in amostra_g
        )
        if len(repetidos) > MAX_LINHAS_NO_RESUMO:
            texto_dup += f"; ... (+{len(repetidos) - MAX_LINHAS_NO_RESUMO} grupo(s) — total: {len(repetidos)})"
        return Divergencia(regra, alem, "identificador repetido: " + texto_dup), None
    return None, f"regra de tipo desconhecido ({t})"


@dataclass
class ResultadoPlanilha:
    planilha: str
    documentos: List[str]
    colunas: Dict[str, Optional[str]]
    linhas_total: int
    linhas_verificadas: int
    filtro: Optional[Dict[str, Any]]
    regras: List[Regra]
    divergencias: List[Divergencia]
    nao_aplicadas: List[Dict[str, str]] = field(default_factory=list)
    resumo_numerico: Optional[Dict[str, Any]] = None

    def como_dict(self) -> Dict[str, Any]:
        out = {
            "planilha": self.planilha, "documentos": list(self.documentos), "colunas": dict(self.colunas),
            "linhas_total": self.linhas_total, "linhas_verificadas": self.linhas_verificadas, "filtro": self.filtro,
            "regras": [r.como_dict() for r in self.regras],
            "divergencias": [d.como_dict() for d in self.divergencias],
            "nao_aplicadas": list(self.nao_aplicadas),
        }
        if self.resumo_numerico is not None:
            out["resumo_numerico"] = dict(self.resumo_numerico)
        return out


MAX_NUMEROS_EXCLUIDAS = 200


def reconciliar_planilha(
    df, planilha: str, regras: List[Regra], identificadores: Dict[str, Optional[str]],
) -> ResultadoPlanilha:
    """
    Aplica cada regra a cada linha. `identificadores`: {documento: número dele}
    — com uma coluna de contrato na planilha, só as linhas do(s) documento(s)
    da regra são conferidas (as outras são contadas e ditas).
    """
    colunas = detectar_colunas(df)
    linhas = _linhas(df, colunas)
    total = len(linhas)
    filtro = None
    numeros = [n for n in identificadores.values() if n]
    if colunas.get("contrato") and numeros:
        # Passada única O(N) com chaves pré-computadas (antes `l not in dentro`
        # fazia busca O(N*M) em lista e serializava dezenas de milhares de ints).
        alvos = {_partes_numero(n) for n in numeros}
        alvos.discard(())
        valores = df[colunas["contrato"]].tolist()
        dentro: List[Linha] = []
        excluidas_nums: List[int] = []
        total_excluidas = 0
        for l, v in zip(linhas, valores):
            pv = _partes_numero(v)
            if pv and pv in alvos:
                dentro.append(l)
            else:
                total_excluidas += 1
                if len(excluidas_nums) < MAX_NUMEROS_EXCLUIDAS:
                    excluidas_nums.append(l.numero)
        filtro = {
            "coluna": colunas["contrato"],
            "valor": ", ".join(numeros),
            "linhas_excluidas": total_excluidas,
            "linhas_excluidas_numeros": excluidas_nums,
        }
        if total_excluidas > MAX_NUMEROS_EXCLUIDAS:
            filtro["linhas_excluidas_truncado"] = True
        linhas = dentro

    todas = list(regras)
    if colunas.get("id") and not any(r.tipo == "DUPLICIDADE" for r in todas):
        todas.append(Regra("", "DUPLICIDADE", colunas["id"], f"cada {colunas['id']} aparece uma vez só (verificação padrão do sistema)", "sistema"))
    numerar(todas)

    divergencias, nao_aplicadas = [], []
    for regra in todas:
        div, motivo = aplicar_regra(regra, linhas)
        if motivo:
            nao_aplicadas.append({"regra": regra.id, "tipo": regra.tipo, "motivo": motivo})
        elif div:
            divergencias.append(div)
    com_valor = [l.valor for l in linhas if l.valor is not None]
    com_data = [l.data for l in linhas if l.data is not None]
    resumo_numerico = {
        "soma_valores": round(sum(com_valor), 2) if com_valor else None,
        "linhas_com_valor": len(com_valor),
        "data_min": min(com_data).isoformat() if com_data else None,
        "data_max": max(com_data).isoformat() if com_data else None,
    }
    return ResultadoPlanilha(planilha, sorted(identificadores), colunas, total, len(linhas), filtro, todas,
                             divergencias, nao_aplicadas, resumo_numerico)


# ======================================================================
# Documento x documento-modelo
# ======================================================================

_RE_CABECA_DE_SECAO = re.compile(
    r"^\s*(?:CL[AÁ]USULA\s|CAP[IÍ]TULO\s|T[IÍ]TULO\s|SE[CÇ][AÃ]O\s|ANEXO\s|"
    r"\d{1,2}(?:\.\d{1,2})*\s*[.)\-–]\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2})"
)
_RE_ORDINAL = re.compile(
    r"^\s*(?:(?:CL[AÁ]USULA|CAP[IÍ]TULO|T[IÍ]TULO|SE[CÇ][AÃ]O|ANEXO)\s+[^\s\-–]+(?:\s+[^\s\-–]+)?\s*[\-–—:]\s*|"
    r"\d{1,2}(?:\.\d{1,2})*\s*[.)\-–]\s*)", re.IGNORECASE)
_PALAVRAS_VAZIAS_TITULO = {"da", "do", "das", "dos", "de", "e", "a", "o", "as", "os", "para", "com", "em", "no", "na"}
SIMILARIDADE_MINIMA_TITULO = 0.6


@dataclass
class Secao:
    titulo: str
    unidades: List[Unidade]

    @property
    def chave(self) -> List[str]:
        sem_ordinal = _RE_ORDINAL.sub("", self.titulo)
        return [w for w in palavras(sem_ordinal) if w not in _PALAVRAS_VAZIAS_TITULO and not w.isdigit()]

    @property
    def texto(self) -> str:
        return " ".join(u.texto for u in self.unidades)

    @property
    def corpo(self) -> str:
        """O texto sem o título (o número da seção não é conteúdo)."""
        t = self.texto
        return t[len(self.titulo):].strip() if t.startswith(self.titulo) else t

    def como_dict(self) -> Dict[str, Any]:
        u = self.unidades[0]
        return {"titulo": self.titulo, "arquivo": u.arquivo, "pagina": u.pagina,
                "paginas": sorted({p for x in self.unidades for p in (x.paginas or [x.pagina])}),
                "texto": self.texto[:600], "texto_marcado": "\n".join(x.texto_marcado for x in self.unidades)}


def secoes_do_documento(unidades: Sequence[Unidade]) -> Tuple[Optional[Secao], List[Secao]]:
    """(preâmbulo, seções). Uma seção começa em cada unidade aberta por título de seção."""
    preambulo: Optional[Secao] = None
    secoes: List[Secao] = []
    for u in unidades:
        primeira = u.texto_marcado.split("\n")
        primeira = next((ln for ln in primeira if ln.strip() and not ln.startswith("--- [Documento:")), u.texto)
        if _RE_CABECA_DE_SECAO.match(primeira):
            titulo = re.sub(r"\s+", " ", primeira).strip()
            secoes.append(Secao(titulo, [u]))
        elif secoes:
            secoes[-1].unidades.append(u)
        elif preambulo is None:
            preambulo = Secao(re.sub(r"\s+", " ", primeira).strip()[:140], [u])
        else:
            preambulo.unidades.append(u)
    return preambulo, secoes


def _semelhanca_titulo(a: Secao, b: Secao) -> float:
    ka, kb = a.chave, b.chave
    if not ka or not kb:
        return 0.0
    jaccard = len(set(ka) & set(kb)) / len(set(ka) | set(kb))
    return max(jaccard, difflib.SequenceMatcher(None, " ".join(ka), " ".join(kb)).ratio())


def _semelhanca_texto(a: str, b: str) -> float:
    return round(difflib.SequenceMatcher(None, palavras(a), palavras(b), autojunk=False).ratio(), 3)


_RE_NUMERO = re.compile(r"\d+(?:[.,]\d+)*\s*%?")


def numeros_do_texto(texto: str) -> List[str]:
    """Números com significado (percentual, valor, prazo, data), normalizados; ignora ordinais de 1 dígito."""
    saida = []
    for m in _RE_NUMERO.finditer(texto or ""):
        n = re.sub(r"\s+", "", m.group(0))
        digitos = re.sub(r"\D", "", n)
        if len(digitos) < 2 and not n.endswith("%"):
            continue
        if n not in saida:
            saida.append(n)
    return saida


def _maior_subsequencia_crescente(seq: List[int]) -> set:
    """Índices de `seq` na maior subsequência crescente (os pares que estão na ordem do modelo)."""
    if not seq:
        return set()
    tam, ant = [1] * len(seq), [-1] * len(seq)
    for i in range(len(seq)):
        for j in range(i):
            if seq[j] < seq[i] and tam[j] + 1 > tam[i]:
                tam[i], ant[i] = tam[j] + 1, j
    i = max(range(len(seq)), key=lambda k: tam[k])
    saida = set()
    while i >= 0:
        saida.add(i)
        i = ant[i]
    return saida


@dataclass
class ParDeSecoes:
    modelo: Secao
    examinado: Secao
    semelhanca_titulo: float
    semelhanca_texto: float
    numeros_ausentes: List[str]
    fora_de_ordem: bool = False

    def como_dict(self) -> Dict[str, Any]:
        return {"modelo": self.modelo.como_dict(), "examinado": self.examinado.como_dict(),
                "semelhanca_titulo": round(self.semelhanca_titulo, 3), "semelhanca_texto": self.semelhanca_texto,
                "numeros_ausentes": list(self.numeros_ausentes), "fora_de_ordem": self.fora_de_ordem}


@dataclass
class ComparacaoDocumentos:
    referencia: str
    examinado: str
    pares: List[ParDeSecoes]
    ausentes: List[Secao]
    adicionais: List[Secao]
    secoes_modelo: int
    secoes_examinado: int

    def como_dict(self) -> Dict[str, Any]:
        return {"referencia": self.referencia, "examinado": self.examinado,
                "secoes_modelo": self.secoes_modelo, "secoes_examinado": self.secoes_examinado,
                "pares": [p.como_dict() for p in self.pares],
                "ausentes": [s.como_dict() for s in self.ausentes],
                "adicionais": [s.como_dict() for s in self.adicionais]}


def comparar_documentos(
    modelo: Sequence[Unidade], examinado: Sequence[Unidade], arquivo_modelo: str, arquivo_examinado: str,
) -> ComparacaoDocumentos:
    _, secoes_m = secoes_do_documento(modelo)
    _, secoes_e = secoes_do_documento(examinado)
    candidatos = sorted(
        ((_semelhanca_titulo(a, b), i, j) for i, a in enumerate(secoes_m) for j, b in enumerate(secoes_e)),
        key=lambda t: (-t[0], t[1], t[2]),
    )
    usados_m, usados_e, pares_idx = set(), set(), []
    for s, i, j in candidatos:
        if s < SIMILARIDADE_MINIMA_TITULO:
            break
        if i in usados_m or j in usados_e:
            continue
        usados_m.add(i)
        usados_e.add(j)
        pares_idx.append((i, j, s))
    pares_idx.sort()
    na_ordem = _maior_subsequencia_crescente([j for _, j, _ in pares_idx])
    pares = []
    for k, (i, j, s) in enumerate(pares_idx):
        a, b = secoes_m[i], secoes_e[j]
        ausentes = [n for n in numeros_do_texto(a.corpo) if n not in numeros_do_texto(b.corpo)]
        pares.append(ParDeSecoes(a, b, s, _semelhanca_texto(a.corpo, b.corpo), ausentes, k not in na_ordem))
    return ComparacaoDocumentos(
        referencia=arquivo_modelo, examinado=arquivo_examinado, pares=pares,
        ausentes=[s for i, s in enumerate(secoes_m) if i not in usados_m],
        adicionais=[s for j, s in enumerate(secoes_e) if j not in usados_e],
        secoes_modelo=len(secoes_m), secoes_examinado=len(secoes_e),
    )
