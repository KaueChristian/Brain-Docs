"""
Vigencia temporal (diferencial #2): em que situacao cada documento estava NA
DATA da transacao auditada.

O que havia antes: a ingestao gravava `status_vigencia`, `vigencia_inicio`,
`vigencia_fim` e `revogado_por`, e nada na consulta lia esses campos. Um RAG
generico trata todo documento como igualmente atual e responde sobre uma norma
revogada com a mesma confianca de uma vigente -- o proprio gabarito do projeto
mostrou o 8B afirmando "a Resolucao CFC no 1.203/2009 ainda esta em vigor" com
a pagina 1 dizendo "Revogada pela Resolucao CFC no 1.599/2020" (PROJECT_CONTEXT
§3, Etapa 3). Corrigir isso por ordem de campos no esquema e probabilistico;
aqui a decisao e em codigo, como o guarda-corpo do BUG-PRM-2.

Duas decisoes de projeto, ambas consequencia de o dado gravado ser uma FOTO:

1. A situacao e CALCULADA NA CONSULTA, contra uma data de referencia. O
   `status_vigencia` gravado na ingestao diz "vigente" para quem tem inicio de
   vigencia, mesmo que a vigencia ja tenha terminado (o contrato do corpus
   venceu em 31/12/2025 e o indice continua sem saber), e "revogado" sem dizer
   desde quando -- uma transacao de 2015 contra uma norma revogada em 2020 nao
   e achado nenhum.

2. `indeterminado` e resposta valida (a mesma regra do ING-4). So se afirma
   "revogado", "encerrado" ou "ainda nao vigente" quando o documento ou a norma
   que o revogou deixam isso estabelecido para aquela data. Sem a data exata da
   revogacao, uma transacao do ano da norma revogadora nao e decidida.

A data de referencia vem, nesta ordem: do cliente (campo `data_referencia`), de
uma data da propria PERGUNTA ("em 10/05/2019", "na data de 3 de marco de 2020")
ou, na falta de ambas, de hoje -- e quem le o parecer fica sabendo qual foi, e
por que o resultado e diferente se ela for outra. Sem data informada, achado de
prazo (contrato vencido) e so aviso, nao desvio: um auditor que examina 2025
nao precisa de um desvio em toda pergunta sobre um contrato que venceu em 2026.

Este modulo e puro (sem indice, sem LLM): quem sabe de arquivos e de sucessoras
e `vigencia_acervo.py`.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from data_processing.metadata_extractor import (
    MESES_RE,
    RE_REVOGACAO_PASSIVA,
    RE_VIGENCIA_ATE,
    RE_VIGOR_DATA,
    ocorrencias,
    parse_data,
)

ORIGEM_PERGUNTA = "pergunta"
ORIGEM_PARAMETRO = "parametro"
ORIGEM_HOJE = "hoje"

VIGENTE = "vigente"
REVOGADO = "revogado"
ENCERRADO = "encerrado"
AINDA_NAO_VIGENTE = "ainda_nao_vigente"
INDETERMINADO = "indeterminado"

SITUACOES = (VIGENTE, REVOGADO, ENCERRADO, AINDA_NAO_VIGENTE, INDETERMINADO)


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ASCII", "ignore").decode("ASCII")


def formatar_data(iso: str) -> str:
    """AAAA-MM-DD -> DD/MM/AAAA (o que o auditor lê); o que não for data volta como veio."""
    try:
        d = date.fromisoformat(iso)
    except (TypeError, ValueError):
        return str(iso or "")
    return f"{d.day:02d}/{d.month:02d}/{d.year:04d}"


def _iso_valido(valor: Any) -> str:
    """Data ISO válida ou ''. Metadado vem do índice: pode estar vazio, ausente ou torto."""
    if not isinstance(valor, str) or not valor:
        return ""
    try:
        date.fromisoformat(valor)
    except ValueError:
        return ""
    return valor


# --------------------------------------------------------------- data de referência


@dataclass(frozen=True)
class DataReferencia:
    """A data contra a qual a vigência dos documentos é conferida, e de onde ela veio."""
    data: date
    origem: str = ORIGEM_HOJE
    nota: str = ""

    @property
    def iso(self) -> str:
        return self.data.isoformat()

    @property
    def informada(self) -> bool:
        """Alguém disse a data da transação (a pergunta ou o cliente), em vez de o sistema assumir hoje?"""
        return self.origem != ORIGEM_HOJE

    def descricao(self) -> str:
        quando = formatar_data(self.iso)
        if self.origem == ORIGEM_PERGUNTA:
            return f"{quando}, informada na pergunta"
        if self.origem == ORIGEM_PARAMETRO:
            return f"{quando}, informada na consulta"
        return f"{quando}, hoje: nenhuma data de transação foi informada"

    def como_dict(self) -> Dict[str, str]:
        return {"data": self.iso, "origem": self.origem, "nota": self.nota}


_ANCORAS = (
    r"(?:\bem|\bna\s+data\s+de|\b[àa]\s+data\s+de|\bno\s+dia|\bdatad[ao]s?\s+(?:de|em)|\bem\s+data\s+de)"
)
_DATA_EXTENSO = r"\d{1,2}\s*[ºo°]?\s+de\s+(?:" + MESES_RE + r")\s+de\s+\d{4}"
_DATA_NUMERICA = r"\d{1,2}[/.-]\d{1,2}[/.-]\d{4}"
# So vale a data que a pergunta ancora como momento do fato ("em 10/05/2019",
# "na data de ..."). Uma data solta ("vigência até 31/12/2025") é o OBJETO da
# pergunta, não a data em que a transação ocorreu.
RE_DATA_ANCORADA = re.compile(_ANCORAS + r"\s+(" + _DATA_EXTENSO + "|" + _DATA_NUMERICA + ")", re.IGNORECASE)


def _data_para_iso(texto: str) -> Optional[str]:
    texto = re.sub(r"(\d{1,2})[.-](\d{1,2})[.-](\d{4})", r"\1/\2/\3", texto or "")
    iso = parse_data(texto)
    if not iso:
        return None
    try:
        date.fromisoformat(iso)  # 31/02/2024 passa pelo reconhecedor e não é data
    except ValueError:
        return None
    return iso


def data_de_referencia(
    pergunta: str, informada: Optional[str] = None, hoje: Optional[date] = None,
) -> DataReferencia:
    """
    A data de referência da consulta: a do cliente, a que a PERGUNTA ancora, ou hoje.

    Use a pergunta ORIGINAL do usuário, não a reescrita da LLM: a reescrita pode
    trocar ou inventar datas (a mesma lição do BUG-COND-1 para página e arquivo).
    Mais de uma data ancorada na pergunta é ambíguo: não se escolhe, assume-se
    hoje e a nota diz por quê.
    """
    hoje = hoje or date.today()
    nota = ""
    if informada:
        try:
            return DataReferencia(date.fromisoformat(informada), ORIGEM_PARAMETRO)
        except ValueError:
            nota = f"a data informada na consulta ({informada}) não é uma data válida e foi ignorada"

    achadas: List[str] = []
    for m in RE_DATA_ANCORADA.finditer(pergunta or ""):
        iso = _data_para_iso(m.group(1))
        if iso and iso not in achadas:
            achadas.append(iso)
    if len(achadas) == 1:
        return DataReferencia(date.fromisoformat(achadas[0]), ORIGEM_PERGUNTA)
    if len(achadas) > 1:
        nota = "a pergunta cita mais de uma data (" + ", ".join(formatar_data(a) for a in achadas) \
            + "); a data de referência não foi inferida"
    return DataReferencia(hoje, ORIGEM_HOJE, nota)


# --------------------------------------------------------------- identidade da norma

# Tipos que têm número próprio e podem revogar ou ser revogados por outra norma.
_TIPO_DOCUMENTO = {
    "resolucao": "resolucao",
    "lei": "lei",
    "lei complementar": "lei",
    "decreto": "decreto",
    "decreto-lei": "decreto",
    "instrucao normativa": "instrucao_normativa",
    "portaria": "portaria",
    "acordao": "acordao",
    "nbc": "norma_tecnica",
}

# Normas Brasileiras de Contabilidade: "NBC TA 200", "NBC TG 1000", "NBC PA 01".
# Não têm ano no nome; a revisão "(R1)" não muda a identidade aqui (a NBC TA 200
# e a NBC TA 200 (R1) tratam da mesma coisa, e é isso que interessa para saber se
# o texto da norma está ou não no acervo). Sem IGNORECASE: a sigla é sempre caixa-alta.
RE_NBC_ID = re.compile(r"\bNBC\s+([A-Z]{1,4})\s*(\d{1,4})\b")

RE_NORMA_ID = re.compile(
    r"\b(lei(?:\s+complementar)?|decreto(?:-lei)?|resolu[cç][aã]o|instru[cç][aã]o\s+normativa|"
    r"portaria|ac[oó]rd[aã]o)"
    r"(?:\s+[A-Za-zÇÃÕ]{2,10}(?:/[A-Za-zÇÃÕ]{2,10})?)?"  # órgão: CFC, CVM, TCU, SGD/ME, SGD/MGI
    r"\s*(?:n[ºo°.]*|n[uú]mero)?\s*"
    r"(\d{1,3}(?:\.\d{3})+|\d+)"                        # número, com ou sem ponto de milhar
    r"(?:\s*/\s*(\d{4}))?",
    re.IGNORECASE,
)

# O título da norma ocupa o começo do documento; um número citado mais adiante
# é de OUTRA norma ("... nos termos da Lei nº 14.133/2021").
CABECALHO_IDENTIDADE = 400

ChaveNorma = Tuple[str, str, str]  # (tipo, número sem pontos, ano ou "")


def _chave(m: "re.Match") -> ChaveNorma:
    tipo = re.sub(r"\s+", " ", _sem_acento(m.group(1)).lower()).strip()
    return tipo, m.group(2).replace(".", ""), m.group(3) or ""


def normas_no_texto(texto: str) -> List[Tuple[int, int, ChaveNorma]]:
    """
    Toda norma que o texto cita, na ordem em que aparece: `(início, fim, chave)`.
    NBC entra com a chave ("nbc", "ta200", "").
    """
    texto = texto or ""
    achados = [(m.start(), m.end(), _chave(m)) for m in RE_NORMA_ID.finditer(texto)]
    achados += [(m.start(), m.end(), ("nbc", (m.group(1) + m.group(2)).lower(), "")) for m in RE_NBC_ID.finditer(texto)]
    return sorted(achados)


def chave_norma(texto: str) -> Optional[ChaveNorma]:
    """A primeira norma que o texto cita, como chave comparável: ("resolucao", "1599", "2020")."""
    achados = normas_no_texto(texto)
    return achados[0][2] if achados else None


def ano_da_norma(texto: str) -> Optional[int]:
    chave = chave_norma(texto)
    return int(chave[2]) if chave and chave[2] else None


def identidade_do_documento(nome_arquivo: str, cabecalho: str, tipo_documento: str) -> Optional[ChaveNorma]:
    """
    Qual norma o documento É (não as que ele cita): a primeira do tipo do próprio
    documento no título, ou, na falta, o que o nome do arquivo diz.

    Só documento de tipo normativo tem identidade. Um contrato que cita a Lei
    14.133/2021 não É a Lei 14.133/2021: sem esta trava, "revogado pela Lei
    14.133/2021" apontaria para o primeiro contrato do acervo que a cite.
    """
    if tipo_documento not in _TIPO_DOCUMENTO.values():
        return None
    for _, _, chave in normas_no_texto((cabecalho or "")[:CABECALHO_IDENTIDADE]):
        # Ano obrigatório, menos para NBC, que não tem ano no nome.
        if _TIPO_DOCUMENTO.get(chave[0]) == tipo_documento and (chave[2] or chave[0] == "nbc"):
            return chave
    base = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", nome_arquivo or "")
    base = re.sub(r"[_-]+", " ", base)
    m = re.search(
        r"(resolu[cç][aã]o|lei|decreto|portaria|instru[cç][aã]o\s+normativa|ac[oó]rd[aã]o)\s+(?:[A-Za-z]{2,10}\s+)?"
        r"(\d{1,3}(?:\.\d{3})+|\d+)\s+(\d{4})",
        base, re.IGNORECASE,
    )
    if m:
        chave = _chave(m)
        if _TIPO_DOCUMENTO.get(chave[0]) == tipo_documento:
            return chave
    return None


def mesma_norma(a: Optional[ChaveNorma], b: Optional[ChaveNorma]) -> bool:
    """Mesmo tipo e número; o ano tem de bater quando os dois o trazem."""
    if not a or not b:
        return False
    if _TIPO_DOCUMENTO.get(a[0]) != _TIPO_DOCUMENTO.get(b[0]) or a[1] != b[1]:
        return False
    return not (a[2] and b[2]) or a[2] == b[2]


# --------------------------------------------------------------- avaliação


@dataclass
class ItemVigencia:
    """A situação de UM documento na data de referência, com o porquê."""
    arquivo: str
    situacao: str = INDETERMINADO
    motivo: str = ""
    # Indeterminado COM algo a dizer ao auditor (ex.: a data cai no ano da revogação).
    incerto: bool = False
    revogado_por: str = ""
    # Os arquivos do acervo que são a norma revogadora / a norma revogada, quando estão lá.
    sucessora: Optional[str] = None
    antecessora: Optional[str] = None
    # Que norma o documento É (tipo, número, ano), quando é documento normativo do registro.
    identidade: Optional[List[str]] = None
    # O parecer trata deste documento (o cita, ou a pergunta cita a norma dele)? Só
    # então a situação vira desvio ou aviso; senão fica só o registro de que foi conferido.
    em_foco: bool = True
    vigencia_inicio: str = ""
    vigencia_fim: str = ""
    data_revogacao: str = ""
    fonte_revogacao: str = ""
    # A frase do próprio documento que evidencia a situação (para conferir e destacar no PDF).
    trecho: str = ""

    @property
    def achado(self) -> bool:
        return self.situacao in (REVOGADO, ENCERRADO, AINDA_NAO_VIGENTE)

    def como_dict(self) -> Dict[str, Any]:
        return {
            "arquivo": self.arquivo, "situacao": self.situacao, "motivo": self.motivo,
            "incerto": self.incerto, "revogado_por": self.revogado_por,
            "sucessora": self.sucessora, "antecessora": self.antecessora,
            "identidade": self.identidade, "em_foco": self.em_foco,
            "vigencia_inicio": self.vigencia_inicio, "vigencia_fim": self.vigencia_fim,
            "data_revogacao": self.data_revogacao, "fonte_revogacao": self.fonte_revogacao,
            "trecho": self.trecho,
        }

    @classmethod
    def de_dict(cls, dados: Dict[str, Any]) -> "ItemVigencia":
        campos = {k: dados[k] for k in cls.__dataclass_fields__ if k in dados}
        return cls(**campos)


@dataclass
class ContextoVigencia:
    """O que a verificação de vigência apurou numa consulta: a data, cada documento e as versões aplicadas."""
    data_referencia: str
    origem: str
    nota: str = ""
    itens: List[ItemVigencia] = field(default_factory=list)
    # Versões em vigor trazidas ao contexto no lugar/ao lado da revogada (ver `vigencia_acervo`).
    versoes: List[Dict[str, Any]] = field(default_factory=list)
    # A verificação falhou (ex.: o registro de normas não pôde ser lido). Nunca em
    # silêncio: o parecer diz que a vigência NÃO foi conferida.
    erro: str = ""

    @property
    def referencia(self) -> DataReferencia:
        return DataReferencia(date.fromisoformat(self.data_referencia), self.origem, self.nota)

    def desvios(self) -> List[ItemVigencia]:
        ref = self.referencia
        return [i for i in self.itens if e_desvio(i, ref)]

    def avisos(self) -> List[ItemVigencia]:
        ref = self.referencia
        return [i for i in self.itens if e_aviso(i, ref)]

    def tem_o_que_dizer(self) -> bool:
        return bool(self.erro or self.desvios() or self.avisos())

    def como_dict(self) -> Dict[str, Any]:
        dados = {
            "data_referencia": self.data_referencia, "origem": self.origem, "nota": self.nota,
            "itens": [i.como_dict() for i in self.itens], "versoes": list(self.versoes),
        }
        if self.erro:
            dados["erro"] = self.erro
        return dados

    @classmethod
    def de_dict(cls, dados: Optional[Dict[str, Any]]) -> Optional["ContextoVigencia"]:
        if not isinstance(dados, dict) or not dados.get("data_referencia"):
            return None
        return cls(
            data_referencia=dados["data_referencia"], origem=dados.get("origem") or ORIGEM_HOJE,
            nota=dados.get("nota") or "",
            itens=[ItemVigencia.de_dict(i) for i in dados.get("itens") or [] if isinstance(i, dict)],
            versoes=list(dados.get("versoes") or []), erro=dados.get("erro") or "",
        )


def chaves_citadas(texto: str) -> List[ChaveNorma]:
    """Todas as normas que o texto cita, como chaves comparáveis."""
    return [chave for _, _, chave in normas_no_texto(texto)]


def _nome_base(nome: str) -> str:
    base = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", _sem_acento(nome or "").strip().lower())
    return re.sub(r"[^a-z0-9]+", "", base)


def trata_do_documento(item: ItemVigencia, arquivos_citados, pergunta: Optional[str]) -> bool:
    """
    O parecer trata deste documento? Sim quando cita o arquivo (Base Normativa ou
    Desvios) ou quando a PERGUNTA cita a norma que ele é ("a Resolução CFC nº
    1.203/2009 ainda vale?") — nesse caso vale mesmo que o modelo se abstenha.

    Existe porque um documento só entra no contexto por ter passado o limiar de
    relevância, e isso não quer dizer que o parecer o use: a pergunta sobre a
    Resolução 9.999/2099 recuperou a Resolução 1.203/2009 e o parecer, que se
    absteve, ganhou um "norma fora de vigência" sobre um documento que não
    tinha nada a ver com ele (validação ao vivo de 17/11/2026).
    """
    if any(_nome_base(a) == _nome_base(item.arquivo) for a in arquivos_citados if a):
        return True
    if item.identidade and len(item.identidade) == 3 and pergunta:
        tipo, numero, ano = item.identidade
        return any(mesma_norma((tipo, numero, ano), c) for c in chaves_citadas(pergunta))
    return False


def e_desvio(item: ItemVigencia, ref: DataReferencia) -> bool:
    """
    Vira desvio material (achado de auditoria)? Norma revogada, sempre: a versão
    aplicável depende da data e o auditor tem de saber. Prazo encerrado e norma
    ainda não vigente, só quando alguém disse a data da transação — sem ela, é
    aviso (ver o texto do módulo).
    """
    if item.situacao == REVOGADO:
        return True
    if item.situacao in (ENCERRADO, AINDA_NAO_VIGENTE):
        return ref.informada
    return False


def e_aviso(item: ItemVigencia, ref: DataReferencia) -> bool:
    """Entra na "Verificação automática" do parecer sem ser desvio."""
    if item.situacao in (ENCERRADO, AINDA_NAO_VIGENTE):
        return not ref.informada
    return item.incerto


def _limite_da_revogacao(
    meta: Dict[str, Any], sucessora: Optional[Tuple[str, Dict[str, Any]]], revogado_por: str,
) -> Tuple[Optional[str], str, str]:
    """
    Desde quando o documento está revogado: `("dia", ISO, fonte)`, `("ano", "2020", fonte)` ou `(None, "", "")`.

    O início de vigência da norma revogadora, quando ela está no acervo, é a
    fronteira mais firme: antes dela a norma antiga ainda valia, a partir dela
    vale a nova, e as duas nunca ficam sem vigente. Depois vem a data que o
    próprio documento declara ("publicada em ..."), depois a publicação da
    revogadora e, por último, só o ano do número dela.
    """
    if sucessora:
        _, meta_suc = sucessora
        inicio = _iso_valido(meta_suc.get("vigencia_inicio"))
        if inicio:
            # O nome do arquivo vai na frase seguinte da descrição ("A norma que a
            # substituiu está no acervo (...)"); repeti-lo aqui duplicava o texto.
            return "dia", inicio, "início de vigência da norma revogadora, que está no acervo"
    declarada = _iso_valido(meta.get("data_revogacao"))
    if declarada:
        return "dia", declarada, "data declarada no próprio documento"
    if sucessora:
        publicada = _iso_valido(sucessora[1].get("data_publicacao"))
        if publicada:
            return "dia", publicada, "publicação da norma revogadora, que está no acervo"
    ano = ano_da_norma(revogado_por)
    if ano:
        return "ano", str(ano), "ano do número da norma revogadora"
    return None, "", ""


def avaliar_documento(
    arquivo: str,
    meta: Dict[str, Any],
    ref: DataReferencia,
    *,
    sucessora: Optional[Tuple[str, Dict[str, Any]]] = None,
    antecessora: Optional[str] = None,
) -> ItemVigencia:
    """
    A situação do documento em `ref`, a partir dos metadados gravados na ingestão.

    `sucessora`: `(arquivo, metadados)` da norma que o revogou, quando está no
    acervo. `antecessora`: o arquivo da norma que ESTE documento revoga.
    """
    meta = meta if isinstance(meta, dict) else {}
    d = ref.iso
    ini = _iso_valido(meta.get("vigencia_inicio"))
    pub = _iso_valido(meta.get("data_publicacao"))
    fim = _iso_valido(meta.get("vigencia_fim"))
    revogado_por = str(meta.get("revogado_por") or "").strip()
    revogado = meta.get("status_vigencia") == REVOGADO or bool(revogado_por)

    item = ItemVigencia(
        arquivo=arquivo, revogado_por=revogado_por,
        sucessora=sucessora[0] if sucessora else None, antecessora=antecessora,
        vigencia_inicio=ini, vigencia_fim=fim,
    )
    inicio = ini or pub  # antes de existir, a norma não vale

    if revogado:
        tipo, valor, fonte = _limite_da_revogacao(meta, sucessora, revogado_por)
        quem = f"revogado por {revogado_por}" if revogado_por else "revogado"
        item.fonte_revogacao = fonte
        if tipo == "dia":
            item.data_revogacao = valor
            if d >= valor:
                item.situacao = REVOGADO
                item.motivo = f"{quem}, a partir de {formatar_data(valor)} ({fonte})"
                return item
        elif tipo == "ano":
            if ref.data.year > int(valor):
                item.situacao = REVOGADO
                item.motivo = f"{quem} em {valor} ({fonte}; o documento não traz a data exata)"
                return item
            if ref.data.year == int(valor):
                item.incerto = True
                item.motivo = (
                    f"{quem} em {valor}, mas sem a data exata: não é possível afirmar se estava em "
                    f"vigor em {formatar_data(d)}"
                )
                return item
        else:
            if ref.origem == ORIGEM_HOJE:
                item.situacao = REVOGADO
                item.motivo = f"{quem}; o documento não informa quando, mas a revogação já havia ocorrido"
                return item
            item.incerto = True
            item.motivo = (
                f"{quem}, sem data de revogação no documento: não é possível afirmar se estava em "
                f"vigor em {formatar_data(d)}"
            )
            return item

    if inicio and d < inicio:
        item.situacao = AINDA_NAO_VIGENTE
        item.motivo = (f"só entra em vigor em {formatar_data(ini)}" if ini
                       else f"só foi publicado em {formatar_data(pub)}")
        return item
    if fim and d > fim:
        item.situacao = ENCERRADO
        item.motivo = f"vigência encerrada em {formatar_data(fim)}"
        return item
    if inicio:
        item.situacao = VIGENTE
        item.motivo = f"em vigor desde {formatar_data(inicio)}" + (f", até {formatar_data(fim)}" if fim else "")
        if revogado and item.data_revogacao:
            item.motivo += f"; só será revogado em {formatar_data(item.data_revogacao)}"
    return item


# --------------------------------------------------------------- textos


def descrever(item: ItemVigencia, ref: DataReferencia, como_aviso: bool = False) -> str:
    """
    O achado em português. Como desvio, a linha do parecer já traz o arquivo e a
    página; como aviso da verificação automática, a frase se apresenta sozinha
    (título e nome do arquivo).
    """
    quando = ref.descricao()
    prefixo = f"\"{item.arquivo}\": " if como_aviso else ""
    motivo = item.motivo if como_aviso else item.motivo[:1].upper() + item.motivo[1:]
    if item.situacao == INDETERMINADO:
        texto = f"{prefixo}{motivo} (data de referência: {quando})."
    else:
        texto = f"{prefixo}{motivo}; data de referência: {quando}."
    if item.situacao == REVOGADO:
        if item.sucessora:
            texto += f" A norma que a substituiu está no acervo (\"{item.sucessora}\")."
        elif item.revogado_por:
            texto += f" A norma que a revogou ({item.revogado_por}) não consta no acervo: o sistema não pode aplicar a versão em vigor."
        if not ref.informada:
            texto += (" Nenhuma data de transação foi informada, então vale a situação de hoje; "
                      "para fatos anteriores à revogação a norma pode ser a aplicável.")
    elif item.situacao == AINDA_NAO_VIGENTE and item.antecessora:
        texto += f" A versão anterior está no acervo (\"{item.antecessora}\")."
    if como_aviso:
        titulo = {
            REVOGADO: "Norma fora de vigência",
            ENCERRADO: "Vigência encerrada",
            AINDA_NAO_VIGENTE: "Norma ainda não vigente",
        }.get(item.situacao, "Vigência indeterminada")
        texto = f"{titulo}: {texto}"
    return texto


def aviso_de_contexto(item: ItemVigencia, ref: DataReferencia) -> str:
    """
    A linha que o sistema põe NO CONTEXTO, logo abaixo do cabeçalho do documento
    fora de vigência. O alerta no topo do prompt não bastou: na validação ao vivo
    de 17/11/2026 o qwen2.5:7b respondeu "em 20/05/2021 a Resolução CFC nº
    1.203/2009 exigia…" lendo o alerta de que ela estava revogada. O aviso ao
    lado do texto é o que o modelo tem diante dos olhos quando o cita.
    """
    return (
        f"AVISO DO SISTEMA (vigência em {formatar_data(ref.iso)}): {item.motivo}. "
        "Não trate o conteúdo deste documento como a regra aplicável nessa data."
    )


def _fim_da_frase(texto: str, a_partir_de: int, limite: int = 260) -> int:
    for m in re.finditer(r"\.(?=\s|$)", texto[a_partir_de:a_partir_de + limite]):
        return a_partir_de + m.end()
    return min(len(texto), a_partir_de + limite)


def _inicio_da_frase(texto: str, ate: int, limite: int = 160) -> int:
    """Onde começa a frase que contém `ate`: depois do último ponto seguido de espaço ou quebra de linha."""
    janela_ini = max(0, ate - limite)
    inicio = janela_ini
    for m in re.finditer(r"\.(?=\s)", texto[janela_ini:ate]):
        inicio = janela_ini + m.end()
    return inicio


_RE_MARCADOR_PAGINA = re.compile(r"---\s*\[Documento:[^\]]*\]\s*---")


def trecho_da_vigencia(texto: str, item: ItemVigencia) -> str:
    """
    A frase do documento que evidencia a situação ("Revogada pela Resolução CFC
    nº 1.599/2020, publicada em 15 de março de 2020."), tirada do texto que o
    modelo recebeu: é ela que o parecer confere e o leitor de PDF destaca.

    Só vale a frase que diz O MESMO que o achado (a mesma norma revogadora, a
    mesma data de fim): um "(Revogado pela Lei X)" de um artigo isolado, ou a
    data de fim de outro prazo, não evidenciam esta situação. '' quando a frase
    não está no que foi entregue (a página do aviso não entrou no contexto).
    """
    if not texto:
        return ""
    if item.situacao == REVOGADO:
        # A frase é desta revogação quando a PRIMEIRA norma que ela cita é a que
        # revogou o documento. Comparar dígitos ou cortar na quebra de linha não
        # serve: o PDF quebra a frase em qualquer lugar ("...Resolução CFC nº" /
        # "1.599/2020"), e a janela de 100 caracteres do regex pode alcançar a
        # revogação seguinte.
        alvo = chave_norma(item.revogado_por)
        regex = RE_REVOGACAO_PASSIVA
        bate = (lambda m: mesma_norma(chave_norma(m.group(1)), alvo)) if alvo else (lambda m: True)
    elif item.situacao == ENCERRADO:
        regex, bate = RE_VIGENCIA_ATE, lambda m: parse_data(m.group(1) or m.group(2) or "") == item.vigencia_fim
    elif item.situacao == AINDA_NAO_VIGENTE and item.vigencia_inicio:
        regex, bate = RE_VIGOR_DATA, lambda m: parse_data(m.group(1)) == item.vigencia_inicio
    else:
        return ""
    for m in ocorrencias(regex, texto):
        if not bate(m):
            continue
        ini = m.start() if item.situacao == REVOGADO else _inicio_da_frase(texto, m.start())
        # Nunca para trás da marca de página: o título da cláusula no pé da página
        # anterior ("CLÁUSULA TERCEIRA - DA VIGÊNCIA", sem ponto final) entrava no
        # trecho, que passava a "começar" na página errada — e o leitor destacava o
        # título em vez da frase (validação na tela, 18/11/2026).
        marcas = [mm.end() for mm in _RE_MARCADOR_PAGINA.finditer(texto, 0, m.start())]
        if marcas and marcas[-1] > ini:
            ini = marcas[-1]
        # O aviso de revogação ocupa a frase em que está e nada depois dela.
        fim = _fim_da_frase(texto, m.start())
        pedaco = _RE_MARCADOR_PAGINA.sub(" ", texto[ini:fim])
        return re.sub(r"\s+", " ", pedaco).strip()
    return ""
