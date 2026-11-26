"""
Parecer estruturado (PRM-3) e estados de evidência verificáveis (PRM-2).

Até a Etapa 3 o modelo devolvia o parecer em markdown livre, e tudo o que ele
dizia sobre a própria evidência ("EVIDÊNCIA DIRETA", "Arquivo X — Página Y")
era texto — nada no sistema conferia. Dois problemas medidos ao vivo vinham
daí: a página da evidência errada em 2 perguntas do gabarito (o fato estava na
página 1 e o parecer citava outra, §6 de 24/09), e o modelo às vezes copiando
uma linha de instrução do prompt para dentro do parecer (BUG-PRM-4).

Aqui o modelo preenche um JSON com esquema fixo (o `format` do Ollama restringe
a geração ao esquema, então a saída é JSON válido por construção) e o código:

1. confere cada trecho citado contra o texto dos documentos que ENTRARAM no
   contexto (não contra o acervo todo: citar o que não leu é exatamente o que
   se quer pegar). O trecho é localizado palavra a palavra, ignorando acento,
   caixa e pontuação; a página vem do marcador `--- [Documento: X | Página: N]
   ---` que precede o trecho no texto, não do que o modelo declarou;
2. corrige arquivo/página quando o trecho está em outro lugar, e marca como
   "não localizado" o que não está em lugar nenhum;
3. calcula as coordenadas do trecho na página (ING-9), que é o que a Etapa 4
   vai desenhar sobre o PDF;
4. aplica as regras dos 3 estados (PRM-2) que antes eram só prosa: evidência
   direta sem nenhum trecho localizado é rebaixada para aproximação; norma
   citada na pergunta e ausente do contexto vira desvio "citação inexistente"
   mesmo que o modelo esqueça (o guarda-corpo do BUG-PRM-2, agora também na
   saída e não só no prompt) — e "citação inexistente" que o modelo invente,
   de norma que a pergunta não cita, é descartada;
5. monta o markdown das 4 seções a partir do JSON — a tela, o laudo e a
   comparação da reexecução continuam lendo as mesmas seções de sempre.

Toda correção feita pelo código fica escrita no próprio parecer ("Verificação
automática"), nunca aplicada em silêncio.
"""

from __future__ import annotations

import difflib
import json
import re
import unicodedata
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Tuple

from langchain_core.utils.json import parse_partial_json
from pydantic import BaseModel, Field

from data_processing.chunker import RE_PAGE_HEADER
from data_processing import coord_store
from data_processing.vigencia import (
    REVOGADO, ContextoVigencia, ItemVigencia, chave_norma, descrever, e_aviso, e_desvio, trata_do_documento,
)
from data_processing.ceticismo import NormasDoAcervo, citacoes_sem_lastro, descrever_sem_lastro

# Versão do contrato do parecer estruturado. Muda quando o esquema ou as regras
# de verificação mudarem de um jeito que torne pareceres antigos incomparáveis.
VERSAO_PARECER = 1

ESTADOS = ("EVIDENCIA_DIRETA", "APROXIMACAO_FUNDAMENTADA", "ABSTENCAO")
ROTULO_ESTADO = {
    "EVIDENCIA_DIRETA": "EVIDÊNCIA DIRETA",
    "APROXIMACAO_FUNDAMENTADA": "APROXIMAÇÃO FUNDAMENTADA",
    "ABSTENCAO": "ABSTENÇÃO",
}

# Os tipos que o MODELO pode apontar (é o enum do esquema de saída dele).
TIPOS_DESVIO = ("NAO_CONFORMIDADE", "LACUNA", "CITACAO_INEXISTENTE")
# Só o sistema emite este (diferencial #2). Fica fora do esquema do modelo de
# propósito: a decisão de que uma norma está fora de vigência é determinística
# (`data_processing/vigencia.py`), e mudar o esquema mudaria o formato de saída
# de toda consulta e de todo dossiê.
TIPO_DESVIO_VIGENCIA = "NORMA_FORA_DE_VIGENCIA"
# Diferencial #5 (fatia determinística): o fundamento remete a uma norma que não
# está na auditoria. Também só do sistema, pelo mesmo motivo.
TIPO_DESVIO_SEM_LASTRO = "NORMA_CITADA_AUSENTE"
# Diferenciais #5 (exigência não evidenciada) e #4 (reconciliação, comparação com
# o modelo): achados das análises de `ai_engine/analises.py`, também só do sistema.
TIPOS_DESVIO_ANALISE = ("EXIGENCIA_NAO_EVIDENCIADA", "DIVERGENCIA_RECONCILIACAO", "SECAO_AUSENTE", "SECAO_DIVERGENTE")
ROTULO_DESVIO = {
    "NAO_CONFORMIDADE": "Não conformidade",
    "LACUNA": "Lacuna",
    "CITACAO_INEXISTENTE": "Citação inexistente",
    TIPO_DESVIO_VIGENCIA: "Norma fora de vigência",
    TIPO_DESVIO_SEM_LASTRO: "Norma citada fora do acervo",
    "EXIGENCIA_NAO_EVIDENCIADA": "Exigência não evidenciada",
    "DIVERGENCIA_RECONCILIACAO": "Divergência na reconciliação",
    "SECAO_AUSENTE": "Seção do modelo ausente",
    "SECAO_DIVERGENTE": "Seção divergente do modelo",
}

# Limites do esquema: mais itens que isso não é parecer, é laço de repetição
# (o llama3.1 entrou num, medido em 24/09). O teto de tokens já corta, mas aqui
# o esquema nem deixa a lista crescer.
MAX_ITENS_BASE = 8
MAX_ITENS_DESVIO = 8

_ITEM_BASE_SCHEMA = {
    "type": "object",
    "properties": {
        "arquivo": {"type": "string"},
        "pagina": {"type": "integer"},
        "trecho_citado": {"type": "string"},
        "fundamento": {"type": "string"},
    },
    "required": ["arquivo", "pagina", "trecho_citado", "fundamento"],
}

_DESVIO_SCHEMA = {
    "type": "object",
    "properties": {
        "tipo": {"type": "string", "enum": list(TIPOS_DESVIO)},
        "descricao": {"type": "string"},
        "arquivo": {"type": "string"},
        "pagina": {"type": "integer"},
        "trecho_citado": {"type": "string"},
    },
    "required": ["tipo", "descricao", "arquivo", "pagina", "trecho_citado"],
}

# A ordem das propriedades é a ordem em que o modelo GERA, e foi escolhida por
# medição (gabarito completo, 13 perguntas x 3, 10/11/2026, três ordens):
# - conclusão primeiro (parecer, estado, lacuna, base, desvios): 36/39 — o
#   modelo cravava a resposta antes de olhar os trechos e depois procurava um
#   que a justificasse: "A Resolução CFC nº 1.203/2009 ainda está em vigor",
#   citando o artigo de entrada em vigor, quando a página 1 diz "Revogada pela
#   Resolução CFC nº 1.599/2020" (0/3; em markdown livre, 3/3);
# - trechos, conclusão e desvios por último: 36/39 — o modelo encheu a lista de
#   trechos com os artigos de fiscalização que o edital repete, não chegou ao
#   artigo das sanções e concluiu que o edital não as prevê (0/3);
# - trechos, DESVIOS e só então a conclusão (a atual, a sequência literal do
#   PRM-1: extrair a regra, contrastar e apontar, concluir): 39/39. O defeito
#   medido nela — desvios inventados, sobretudo "citação inexistente" de norma
#   que a pergunta não cita — é tratado no código (`_citacao_inexistente_procede`)
#   e no prompt (a lista fica vazia quando a resposta foi achada).
# A tela mostra o parecer final na ordem de sempre (Parecer primeiro); só o
# rascunho do streaming segue a ordem de geração.
SCHEMA_PARECER: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "base_normativa": {"type": "array", "items": _ITEM_BASE_SCHEMA, "maxItems": MAX_ITENS_BASE},
        "desvios_materiais": {"type": "array", "items": _DESVIO_SCHEMA, "maxItems": MAX_ITENS_DESVIO},
        "parecer": {"type": "string"},
        "estado": {"type": "string", "enum": list(ESTADOS)},
        "lacuna": {"type": "string"},
    },
    "required": ["base_normativa", "desvios_materiais", "parecer", "estado", "lacuna"],
}

# Cobertura mínima (fração das palavras do trecho citado achadas, em ordem, no
# documento) para o trecho contar como localizado. Abaixo disso o modelo
# parafraseou demais para o trecho servir de citação conferível.
COBERTURA_MINIMA = 0.75
# Trecho com menos palavras que isso não identifica lugar nenhum ("Art. 5").
PALAVRAS_MINIMAS_TRECHO = 3
# Tamanho máximo do trecho mostrado no parecer (o localizado pode ser longo).
MAX_CARACTERES_TRECHO = 420


# ---------------------------------------------------------------- modelos


class ItemBaseModelo(BaseModel):
    """Item da Base Normativa como o modelo o preenche."""
    arquivo: str = ""
    pagina: int = 0
    trecho_citado: str = ""
    fundamento: str = ""


class DesvioModelo(BaseModel):
    """Desvio material como o modelo o preenche (arquivo/página/trecho opcionais: "" e 0)."""
    tipo: str = "LACUNA"
    descricao: str = ""
    arquivo: str = ""
    pagina: int = 0
    trecho_citado: str = ""


class ParecerModelo(BaseModel):
    """O JSON que o modelo gera (`SCHEMA_PARECER`)."""
    parecer: str = ""
    estado: str = ""
    lacuna: str = ""
    base_normativa: List[ItemBaseModelo] = Field(default_factory=list)
    desvios_materiais: List[DesvioModelo] = Field(default_factory=list)
    # Campos que só o esquema de uma análise pede (as "avaliacoes" do #5).
    extras: Dict[str, Any] = Field(default_factory=dict)


class CaixaTrecho(BaseModel):
    """Uma faixa (uma linha do trecho) na página, em coordenadas 0..1."""
    pagina: int
    x0: float
    y0: float
    x1: float
    y1: float


class Localizacao(BaseModel):
    """
    Onde o código achou (ou não) o trecho citado.

    - `conferido`: o trecho está no arquivo e na página que o modelo declarou;
    - `local_corrigido`: está, mas em outra página (ou outro arquivo) — a
      página/arquivo do item foram trocados pelos verdadeiros;
    - `nao_localizado`: nenhum documento do contexto contém o trecho;
    - `sem_trecho`: o item não citou trecho (desvio do tipo lacuna, por exemplo).
    """
    situacao: Literal["conferido", "local_corrigido", "nao_localizado", "sem_trecho"]
    arquivo_declarado: str = ""
    pagina_declarada: Optional[int] = None
    paginas: List[int] = Field(default_factory=list)
    trecho_localizado: Optional[str] = None
    cobertura: float = 0.0
    coordenadas: List[CaixaTrecho] = Field(default_factory=list)


class EvidenciaVerificada(BaseModel):
    """Item da Base Normativa depois da conferência. `arquivo`/`pagina` são os verdadeiros."""
    arquivo: str
    pagina: Optional[int] = None
    trecho_citado: str
    fundamento: str = ""
    verificacao: Localizacao


class DesvioVerificado(BaseModel):
    tipo: Literal["NAO_CONFORMIDADE", "LACUNA", "CITACAO_INEXISTENTE", "NORMA_FORA_DE_VIGENCIA", "NORMA_CITADA_AUSENTE",
                  "EXIGENCIA_NAO_EVIDENCIADA", "DIVERGENCIA_RECONCILIACAO", "SECAO_AUSENTE", "SECAO_DIVERGENTE"]
    descricao: str
    arquivo: Optional[str] = None
    pagina: Optional[int] = None
    trecho_citado: Optional[str] = None
    verificacao: Localizacao
    # "sistema": acrescentado pelo código (ex.: citação inexistente que o modelo omitiu).
    origem: Literal["modelo", "sistema"] = "modelo"


class ItemRelacao(BaseModel):
    arquivo: str
    pagina: Optional[int] = None
    conferido: bool


class ParecerVerificado(BaseModel):
    """
    O parecer que sai do sistema: o que o modelo disse, conferido pelo código.
    É este objeto que vai para a tela (`parecer` no fim do stream), para o
    dossiê de reprodutibilidade e, na Etapa 4, para o visualizador de PDF.
    """
    versao: int = VERSAO_PARECER
    estado: Literal["EVIDENCIA_DIRETA", "APROXIMACAO_FUNDAMENTADA", "ABSTENCAO"]
    # O que o modelo declarou; None quando o parecer foi emitido pelo sistema
    # sem chamar o modelo (abstenção por falta de documento pertinente).
    estado_declarado: Optional[str] = None
    parecer: str
    lacuna: str = ""
    base_normativa: List[EvidenciaVerificada] = Field(default_factory=list)
    desvios_materiais: List[DesvioVerificado] = Field(default_factory=list)
    relacao_evidencias: List[ItemRelacao] = Field(default_factory=list)
    # Cada correção que o código fez sobre o que o modelo disse, em português.
    ajustes: List[str] = Field(default_factory=list)
    # Normas citadas na pergunta e ausentes do contexto (guarda-corpo BUG-PRM-2).
    referencias_nao_evidenciadas: List[str] = Field(default_factory=list)
    # Diferencial #2: a data de referência e a situação de cada documento do
    # contexto (`ContextoVigencia.como_dict`). None quando a consulta não passou
    # pela verificação (abstenção, tabular) e nos pareceres anteriores a ela.
    vigencia: Optional[Dict[str, Any]] = None
    # Diferencial #5: as normas que a auditoria tinha como documento próprio na
    # consulta (`NormasDoAcervo.como_dict`). A reexecução confere contra estas.
    normas_do_acervo: Optional[Dict[str, Any]] = None
    # Diferenciais #1, #4 e #5: a análise determinística que a pergunta pediu
    # (varredura, exigências, reconciliação, comparação) e o resultado dela —
    # `ai_engine/analises.py`. None na consulta comum.
    analise: Optional[Dict[str, Any]] = None
    origem: Literal["modelo", "sistema"] = "modelo"


@dataclass
class TrechoContexto:
    """Um documento que entrou no contexto do modelo, com o texto exato entregue."""
    arquivo: str
    conteudo: str
    pagina_inicial: Optional[int] = None
    pagina_final: Optional[int] = None


@dataclass
class ResultadoSintese:
    """O que a síntese devolve às rotas e à reexecução."""
    markdown: str
    parecer: Optional[ParecerVerificado]
    bruto: str
    cortada: bool
    metadados: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------- localização


_RE_TOKEN = re.compile(r"[^\W_]+")


def _norm(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ASCII", "ignore").decode("ASCII").lower()


@dataclass
class _Tok:
    norm: str
    ini: int
    fim: int
    pagina: Optional[int]


def _tokens(texto: str, ini: int, fim: int, pagina: Optional[int]) -> List[_Tok]:
    saida = []
    for m in _RE_TOKEN.finditer(texto, ini, fim):
        n = _norm(m.group(0))
        if n:
            saida.append(_Tok(n, m.start(), m.end(), pagina))
    return saida


def _tokens_com_pagina(trecho: TrechoContexto) -> List[_Tok]:
    """
    Palavras do documento com a página de cada uma, tirada do marcador que a
    precede. Os marcadores em si não viram palavra (senão "Documento", o nome
    do arquivo e "Página" casariam com qualquer citação).
    """
    texto = trecho.conteudo or ""
    pagina = trecho.pagina_inicial
    pos = 0
    toks: List[_Tok] = []
    for m in RE_PAGE_HEADER.finditer(texto):
        toks.extend(_tokens(texto, pos, m.start(), pagina))
        pagina = int(m.group(2))
        pos = m.end()
    toks.extend(_tokens(texto, pos, len(texto), pagina))
    return toks


def _palavras(texto: str) -> List[str]:
    return [t.norm for t in _tokens(texto or "", 0, len(texto or ""), None)]


def _melhor_casamento(citado: List[str], doc: List[_Tok]) -> Tuple[float, int, int]:
    """
    (cobertura, início, fim) do melhor lugar de `doc` para o trecho `citado`.

    Primeiro a maior sequência contínua em comum (a âncora); depois, numa janela
    em volta dela, os blocos em ordem que cobrem o resto do trecho — o modelo
    costuma pular uma palavra, trocar uma vírgula ou cortar com reticências, e
    isso não deve reprovar uma citação que está, no essencial, no documento.
    Blocos de uma palavra só fora da âncora não contam (um "de" solto casaria
    em qualquer lugar e esticaria o trecho).
    """
    if not citado or not doc:
        return 0.0, -1, -1
    normas = [t.norm for t in doc]
    sm = difflib.SequenceMatcher(None, citado, normas, autojunk=False)
    ancora = sm.find_longest_match(0, len(citado), 0, len(normas))
    if ancora.size == 0:
        return 0.0, -1, -1

    folga = 5
    a = max(0, ancora.b - ancora.a - folga)
    b = min(len(normas), ancora.b + (len(citado) - ancora.a) + folga)
    janela = difflib.SequenceMatcher(None, citado, normas[a:b], autojunk=False)
    blocos = [
        bl for bl in janela.get_matching_blocks()
        if bl.size >= 2 or (bl.size >= 1 and len(citado) <= 2)
    ]
    if not blocos:
        return ancora.size / len(citado), ancora.b, ancora.b + ancora.size
    casadas = sum(bl.size for bl in blocos)
    inicio = a + blocos[0].b
    fim = a + blocos[-1].b + blocos[-1].size
    return casadas / len(citado), inicio, fim


def _mesmo_arquivo(a: str, b: str) -> bool:
    def base(x: str) -> str:
        x = _norm(x).strip()
        x = re.sub(r"\.(pdf|txt|csv|json)$", "", x)
        return re.sub(r"[^a-z0-9]+", "", x)
    return bool(a) and bool(b) and base(a) == base(b)


def _limpar_trecho(texto: str) -> str:
    texto = RE_PAGE_HEADER.sub(" ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def _coordenadas(arquivo: str, toks: List[_Tok]) -> List[CaixaTrecho]:
    """Faixas (uma por linha) do trecho em cada página que ele ocupa."""
    caixas: List[CaixaTrecho] = []
    por_pagina: Dict[int, List[str]] = {}
    for t in toks:
        if t.pagina is not None:
            por_pagina.setdefault(t.pagina, []).append(t.norm)
    for pagina, palavras in por_pagina.items():
        try:
            achadas = coord_store.caixas_do_trecho(arquivo, pagina, " ".join(palavras))
        except Exception as e:  # coordenada é acessório: falhar aqui não derruba o parecer
            print(f"[parecer] Falha ao ler coordenadas de {arquivo} p.{pagina}: {e}")
            achadas = []
        for linha in coord_store.agrupar_em_linhas(achadas):
            caixas.append(CaixaTrecho(pagina=pagina, **linha))
    return caixas


def localizar_citacao(
    trecho_citado: str,
    arquivo: str,
    pagina: Optional[int],
    contexto: List[TrechoContexto],
) -> Tuple[Localizacao, str, Optional[int]]:
    """
    Procura o trecho citado nos documentos do contexto e diz onde ele está.

    Devolve `(localização, arquivo verdadeiro, página verdadeira)`. Quando o
    trecho não é achado, arquivo e página são os declarados (não há o que pôr
    no lugar) e a localização diz `nao_localizado`.

    Procura primeiro no arquivo declarado; se não achar ali, em todos os outros
    (o modelo às vezes troca o arquivo de dois documentos parecidos).
    """
    pagina_decl = pagina if pagina and pagina > 0 else None
    citado = _palavras(trecho_citado)
    if len(citado) < PALAVRAS_MINIMAS_TRECHO:
        loc = Localizacao(
            situacao="sem_trecho" if not citado else "nao_localizado",
            arquivo_declarado=arquivo, pagina_declarada=pagina_decl,
        )
        return loc, arquivo, pagina_decl

    declarados = [t for t in contexto if _mesmo_arquivo(t.arquivo, arquivo)]
    outros = [t for t in contexto if not any(t is d for d in declarados)]

    def na_pagina_declarada(toks, ini, fim) -> bool:
        return pagina_decl is not None and any(t.pagina == pagina_decl for t in toks[ini:fim])

    # Texto repetido em mais de um lugar (o edital do corpus repete artigos
    # entre páginas): com casamento igual, vence o lugar que o modelo declarou —
    # "corrigir" para a outra ocorrência seria inventar um erro que ele não fez.
    melhor_cob, melhor_doc, melhor_toks, melhor_ini, melhor_fim = 0.0, None, [], -1, -1
    melhor_no_declarado = False
    for grupo in (declarados, outros):
        for doc in grupo:
            toks = _tokens_com_pagina(doc)
            cob, ini, fim = _melhor_casamento(citado, toks)
            no_declarado = cob > 0 and na_pagina_declarada(toks, ini, fim)
            if cob > melhor_cob + 1e-9 or (abs(cob - melhor_cob) <= 1e-9 and no_declarado and not melhor_no_declarado):
                melhor_cob, melhor_doc, melhor_toks, melhor_ini, melhor_fim = cob, doc, toks, ini, fim
                melhor_no_declarado = no_declarado
        if melhor_cob >= COBERTURA_MINIMA:
            break  # achado no arquivo declarado: não procura nos outros

    if melhor_doc is None or melhor_cob < COBERTURA_MINIMA:
        loc = Localizacao(
            situacao="nao_localizado", arquivo_declarado=arquivo,
            pagina_declarada=pagina_decl, cobertura=round(melhor_cob, 3),
        )
        return loc, arquivo, pagina_decl

    span = melhor_toks[melhor_ini:melhor_fim]
    paginas = sorted({t.pagina for t in span if t.pagina is not None})
    pagina_real = span[0].pagina if span[0].pagina is not None else (paginas[0] if paginas else None)
    texto = _limpar_trecho(melhor_doc.conteudo[span[0].ini:span[-1].fim])

    mesmo_arquivo = _mesmo_arquivo(melhor_doc.arquivo, arquivo)
    mesma_pagina = (pagina_decl in paginas) if paginas else pagina_decl is None
    loc = Localizacao(
        situacao="conferido" if (mesmo_arquivo and mesma_pagina) else "local_corrigido",
        arquivo_declarado=arquivo,
        pagina_declarada=pagina_decl,
        paginas=paginas,
        trecho_localizado=texto,
        cobertura=round(melhor_cob, 3),
        coordenadas=_coordenadas(melhor_doc.arquivo, span),
    )
    return loc, melhor_doc.arquivo, pagina_real


# ---------------------------------------------------------------- verificação (PRM-2)


def _digitos(texto: str) -> str:
    return re.sub(r"\D+", "", texto or "")


def _cita_referencia(desvio: DesvioVerificado, ref: str) -> bool:
    """O desvio de citação inexistente fala desta norma? (pelo número, que é o que a identifica)."""
    numero = _digitos(ref)
    return bool(numero) and numero in _digitos(desvio.descricao + " " + (desvio.trecho_citado or ""))


def _descrever_local(arquivo: str, pagina: Optional[int]) -> str:
    return f"{arquivo}, página {pagina}" if pagina else arquivo


_RE_NUMERO = re.compile(r"\d[\d./\-]*\d|\d")


def _numeros_de_referencia(texto: str) -> set:
    """Números que identificam norma ("9.999/2099" -> "99992099"), com 3+ dígitos."""
    return {d for d in (re.sub(r"\D", "", m) for m in _RE_NUMERO.findall(texto or "")) if len(d) >= 3}


def _citacao_inexistente_procede(desvio: DesvioModelo, pergunta: str) -> bool:
    """
    "Citação inexistente" do modelo só é achado se a PERGUNTA cita uma norma
    (tipo + número) — e, se o desvio cita número, tem de ser o dela. Medido em
    10/11/2026: o modelo registrou "a pergunta menciona a Resolução CFC nº
    9.999/2099" numa pergunta sobre o valor do contrato (tirou de outro
    documento do contexto) e "art. 96 da Lei 14.133/2021" numa sobre a garantia.

    Não usa o detector de "norma ausente do contexto": a primeira versão usava,
    e descartou o achado CERTO da pergunta sobre a Resolução 9.999/2099, porque
    o número dela aparece no contexto dentro de um documento que só lista
    perguntas (mencionar o número não é conter a norma).
    """
    from ai_engine.prompts import referencias_na_pergunta

    refs = referencias_na_pergunta(pergunta)
    if not refs:
        return False
    citados = _numeros_de_referencia(desvio.descricao + " " + desvio.trecho_citado)
    return not citados or bool(citados & _numeros_de_referencia(" ".join(refs)))


def _desvio_sem_lastro(c, normas: NormasDoAcervo, paginas: List[int]) -> DesvioVerificado:
    """
    O desvio "norma citada fora do acervo" (diferencial #5). O trecho é a própria
    citação ("Lei nº 14.133/2021"), localizada DENTRO do fundamento que a contém,
    página por página do fundamento: é o que o leitor de PDF destaca, com o motivo.

    Procurar no documento inteiro destacava a primeira ocorrência da lei — no
    contrato do corpus, o cabeçalho da página 1, e não a cláusula da garantia, na
    2, em que o parecer se apoiava (validação ao vivo, 18/11/2026).
    """
    descricao = descrever_sem_lastro(c, normas.com_recorte)
    loc, arquivo, pagina = Localizacao(situacao="nao_localizado"), c.arquivo, c.pagina
    for pg in (paginas or [c.pagina]):
        restrito = [TrechoContexto(arquivo=c.arquivo, conteudo=c.fundamento or c.citacao, pagina_inicial=pg, pagina_final=pg)]
        achado = localizar_citacao(c.citacao, c.arquivo, pg, restrito)
        if achado[0].situacao in ("conferido", "local_corrigido"):
            loc, arquivo, pagina = achado
            if loc.coordenadas:  # a página em que a citação de fato está desenhada
                break
    if loc.situacao not in ("conferido", "local_corrigido"):
        # Citação curta demais para localizar ("Portaria nº 5"): o achado vale, sem destaque.
        return DesvioVerificado(
            tipo=TIPO_DESVIO_SEM_LASTRO, descricao=descricao, arquivo=c.arquivo, pagina=c.pagina,
            verificacao=Localizacao(situacao="sem_trecho", arquivo_declarado=c.arquivo), origem="sistema",
        )
    return DesvioVerificado(
        tipo=TIPO_DESVIO_SEM_LASTRO, descricao=descricao, arquivo=arquivo or c.arquivo, pagina=pagina,
        trecho_citado=c.citacao, verificacao=loc, origem="sistema",
    )


# Desvio do modelo que fala da vigência do documento (revogação, prazo vencido,
# norma que ainda não vigorava): é o assunto do achado do sistema.
_RE_DESVIO_DE_VIGENCIA = re.compile(
    r"revog|fora\s+de\s+vigor|n[ãa]o\s+(?:est[áa]|estava|esta)\s+(?:mais\s+)?em\s+vigor|vig[êe]ncia\s+"
    r"(?:encerrad|expirad|vencid)|vencid|expirad|ainda\s+n[ãa]o\s+(?:vigor|estava\s+em\s+vigor|vigente)",
    re.IGNORECASE,
)


def _desvio_de_vigencia(item: ItemVigencia, ref, contexto: List[TrechoContexto]) -> DesvioVerificado:
    """
    O desvio "norma fora de vigência" que o sistema acrescenta (diferencial #2).

    Quando o documento traz a frase que evidencia a situação ("Revogada pela
    Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020"), ela é
    conferida e localizada na página como qualquer outra citação — o que dá ao
    desvio as coordenadas para o leitor de PDF destacá-lo com o motivo (§1,
    comportamento 2). Em documentos longos (multi-pai), se a cláusula de
    vigência não estava entre os trechos recuperados da pergunta, busca nos
    demais pais do próprio arquivo no índice para preservar o destaque visual.
    """
    descricao = descrever(item, ref)
    if not item.trecho:
        return DesvioVerificado(
            tipo=TIPO_DESVIO_VIGENCIA, descricao=descricao, arquivo=item.arquivo,
            verificacao=Localizacao(situacao="sem_trecho", arquivo_declarado=item.arquivo),
            origem="sistema",
        )
    loc, arquivo, pagina = localizar_citacao(item.trecho, item.arquivo, None, contexto)
    if loc.situacao == "nao_localizado":
        from data_processing.vigencia_acervo import pais_do_arquivo

        pais = pais_do_arquivo(item.arquivo)
        if pais:
            ctx_arquivo = []
            for pai in pais:
                meta = getattr(pai, "metadata", None) or {}
                try:
                    pi = int(meta.get("pagina_inicial") or meta.get("pagina"))
                except (TypeError, ValueError):
                    pi = None
                try:
                    pf = int(meta.get("pagina_final") or meta.get("pagina"))
                except (TypeError, ValueError):
                    pf = pi
                ctx_arquivo.append(
                    TrechoContexto(
                        arquivo=item.arquivo,
                        conteudo=getattr(pai, "page_content", "") or "",
                        pagina_inicial=pi,
                        pagina_final=pf,
                    )
                )
            loc_arq, arq_real, pag_real = localizar_citacao(item.trecho, item.arquivo, None, ctx_arquivo)
            if loc_arq.situacao in ("conferido", "local_corrigido"):
                loc, arquivo, pagina = loc_arq, arq_real, pag_real
    if loc.situacao == "local_corrigido":
        # Ninguém declarou página, então não há o que corrigir: o trecho foi achado.
        loc = loc.model_copy(update={"situacao": "conferido", "pagina_declarada": None})
    return DesvioVerificado(
        tipo=TIPO_DESVIO_VIGENCIA, descricao=descricao, arquivo=arquivo or item.arquivo, pagina=pagina,
        trecho_citado=item.trecho, verificacao=loc, origem="sistema",
    )


def verificar_parecer(
    modelo: ParecerModelo,
    contexto: List[TrechoContexto],
    referencias_nao_evidenciadas: Optional[List[str]] = None,
    pergunta: Optional[str] = None,
    vigencia: Optional[ContextoVigencia] = None,
    normas: Optional[NormasDoAcervo] = None,
    analise: Optional[Dict[str, Any]] = None,
) -> ParecerVerificado:
    """
    Confere o parecer do modelo contra o contexto e aplica as regras dos 3
    estados. `pergunta` (quando informada) serve para descartar "citação
    inexistente" de norma que a pergunta não cita. `vigencia` (diferencial #2)
    acrescenta, em código, o desvio de cada norma fora de vigência na data de
    referência e o aviso do que só merece nota — quer o modelo lembre ou não.
    `normas` (diferencial #5) acrescenta o desvio de cada norma que o fundamento
    conferido cita e que a auditoria não tem. `analise` (diferenciais #1, #4 e
    #5): o resultado da análise do acervo que a pergunta pediu; os achados dela
    entram como desvios do sistema (`ai_engine.analises.aplicar_analise`).
    """
    refs = list(referencias_nao_evidenciadas or [])
    ajustes: List[str] = []

    estado_decl = modelo.estado if modelo.estado in ESTADOS else None
    if estado_decl is None:
        # O esquema restringe o valor; isto só acontece com saída recuperada de
        # um JSON cortado no teto de tokens antes do campo "estado".
        ajustes.append("O modelo não declarou o estado da evidência; o sistema registrou abstenção.")
    estado = estado_decl or "ABSTENCAO"

    base: List[EvidenciaVerificada] = []
    for item in modelo.base_normativa:
        if not (item.trecho_citado.strip() or item.arquivo.strip()):
            continue
        loc, arquivo, pagina = localizar_citacao(item.trecho_citado, item.arquivo, item.pagina, contexto)
        base.append(EvidenciaVerificada(
            arquivo=arquivo or item.arquivo, pagina=pagina,
            trecho_citado=item.trecho_citado.strip(), fundamento=item.fundamento.strip(),
            verificacao=loc,
        ))
        if loc.situacao == "local_corrigido":
            ajustes.append(
                f"Base Normativa: o trecho citado como {_descrever_local(loc.arquivo_declarado, loc.pagina_declarada)} "
                f"está em {_descrever_local(arquivo, pagina)}; a referência foi corrigida."
            )

    desvios: List[DesvioVerificado] = []
    for d in modelo.desvios_materiais:
        if not d.descricao.strip():
            continue
        tipo = d.tipo if d.tipo in TIPOS_DESVIO else "LACUNA"
        if tipo == "CITACAO_INEXISTENTE" and pergunta is not None and not _citacao_inexistente_procede(d, pergunta):
            ajustes.append(
                f"Desvios Materiais: o modelo apontou uma citação inexistente que a pergunta não faz "
                f"(\"{_encurtar(d.descricao, 160)}\"); o achado foi descartado."
            )
            continue
        if d.trecho_citado.strip():
            loc, arquivo, pagina = localizar_citacao(d.trecho_citado, d.arquivo, d.pagina, contexto)
            if loc.situacao == "local_corrigido":
                ajustes.append(
                    f"Desvios Materiais: o trecho citado como {_descrever_local(loc.arquivo_declarado, loc.pagina_declarada)} "
                    f"está em {_descrever_local(arquivo, pagina)}; a referência foi corrigida."
                )
        else:
            loc = Localizacao(situacao="sem_trecho", arquivo_declarado=d.arquivo,
                              pagina_declarada=d.pagina if d.pagina > 0 else None)
            arquivo, pagina = (d.arquivo or None), (d.pagina if d.pagina > 0 else None)
        desvios.append(DesvioVerificado(
            tipo=tipo, descricao=d.descricao.strip(), arquivo=arquivo or None, pagina=pagina,
            trecho_citado=d.trecho_citado.strip() or None, verificacao=loc,
        ))

    # BUG-PRM-2, agora na saída: norma citada na pergunta que não está em
    # nenhum trecho do contexto é achado de auditoria, quer o modelo lembre de
    # registrá-la ou não.
    for ref in refs:
        if not any(d.tipo == "CITACAO_INEXISTENTE" and _cita_referencia(d, ref) for d in desvios):
            desvios.append(DesvioVerificado(
                tipo="CITACAO_INEXISTENTE",
                descricao=f"Citação inexistente na base documental fornecida: \"{ref}\" não consta em nenhum documento consultado.",
                verificacao=Localizacao(situacao="sem_trecho"),
                origem="sistema",
            ))
            ajustes.append(f"Desvios Materiais: o sistema registrou a citação inexistente \"{ref}\", que o modelo não apontou.")

    # Diferencial #2: vigência na data de referência, decidida em código.
    revogadoras = []  # normas que revogaram um documento em foco: o desvio de vigência já fala delas
    if vigencia is not None and vigencia.erro:
        ajustes.append(
            f"Vigência NÃO conferida: a verificação falhou ({vigencia.erro}). Nada neste parecer "
            "garante que as normas citadas estavam em vigor na data da transação."
        )
    elif vigencia is not None:
        # Só o documento de que o parecer trata ganha desvio ou aviso: o que entrou
        # no contexto por acaso fica registrado como conferido, e só.
        vigencia = deepcopy(vigencia)
        data_ref = vigencia.referencia
        citados = {e.arquivo for e in base} | {d.arquivo for d in desvios if d.arquivo}
        notas: List[str] = []
        achados_do_parecer: List[DesvioVerificado] = []
        for item in vigencia.itens:
            item.em_foco = trata_do_documento(item, citados, pergunta)
            if not item.em_foco:
                continue
            if e_desvio(item, data_ref):
                achados_do_parecer.append(_desvio_de_vigencia(item, data_ref, contexto))
                if item.situacao == REVOGADO:
                    revogadoras.append(chave_norma(item.revogado_por))
                notas.append(f"Vigência: o parecer trata de \"{item.arquivo}\", que não estava em vigor na data de "
                             f"referência — {item.motivo}. Leia a conclusão com essa ressalva (ver Desvios Materiais).")
            elif e_aviso(item, data_ref):
                notas.append(descrever(item, data_ref, como_aviso=True))
        if notas:
            ajustes.append(f"Vigência conferida na data de referência {data_ref.descricao()}."
                           + (f" Atenção: {vigencia.nota}." if vigencia.nota else ""))
            ajustes.extend(notas)
        # O prompt manda o modelo não repetir o achado de vigência, e o 8B repete
        # (validação ao vivo, 17/11/2026: "não estava em vigor, pois foi revogada
        # pela…" ao lado do desvio do sistema). O do modelo sobre a vigência do
        # MESMO arquivo é substituído pelo do sistema, que tem a data de referência
        # e o trecho conferido; qualquer outro desvio dele sobre o arquivo fica.
        for achado in achados_do_parecer:
            repetidos = [
                d for d in desvios
                if d.origem == "modelo" and d.arquivo and _mesmo_arquivo(d.arquivo, achado.arquivo or "")
                and _RE_DESVIO_DE_VIGENCIA.search(d.descricao)
            ]
            for d in repetidos:
                desvios.remove(d)
                ajustes.append(
                    f"Desvios Materiais: o desvio que o modelo apontou sobre a vigência de \"{achado.arquivo}\" "
                    f"(\"{_encurtar(d.descricao, 120)}\") coincide com o achado do sistema e foi substituído por ele."
                )
        desvios.extend(achados_do_parecer)

    # Diferencial #5 (fatia determinística): o fundamento conferido remete a uma
    # norma que a auditoria não tem. Só trecho que o código achou no documento.
    if normas is not None and normas.erro:
        ajustes.append(f"Normas citadas NÃO conferidas contra o acervo: o registro de normas falhou ({normas.erro}).")
    elif normas is not None:
        fundamentos = [
            (e.arquivo, e.pagina, e.verificacao.trecho_localizado or e.trecho_citado)
            for e in base if e.verificacao.situacao in ("conferido", "local_corrigido")
        ]
        ja_apontadas = [chave_norma(r) for r in refs] + revogadoras
        paginas_do_fundamento = {(e.arquivo, e.pagina): list(e.verificacao.paginas or []) for e in base}
        for c in citacoes_sem_lastro(fundamentos, normas, ja_apontadas):
            desvios.append(_desvio_sem_lastro(c, normas, paginas_do_fundamento.get((c.arquivo, c.pagina), [])))

    # Diferenciais #1, #4 e #5: os achados da análise do acervo, conferidos pelo código.
    analise_aplicada = None
    if analise is not None:
        from ai_engine.analises import aplicar_analise

        analise_aplicada = aplicar_analise(analise, desvios, ajustes, modelo.extras, contexto)

    conferidas =[e for e in base if e.verificacao.situacao in ("conferido", "local_corrigido")]
    nao_localizadas = [e for e in base if e.verificacao.situacao == "nao_localizado"]
    nao_localizadas += [d for d in desvios if d.verificacao.situacao == "nao_localizado"]

    lacuna = modelo.lacuna.strip()
    # Guarda-corpo da reconciliação em lote (#4): quando o código já localizou
    # o documento e conferiu 100% das linhas da planilha, o 7B não pode declarar
    # falsa abstenção (E02) nem "aproximação" quando todas as linhas foram
    # verificadas sem divergências (R06).
    if (
        estado in ("ABSTENCAO", "APROXIMACAO_FUNDAMENTADA")
        and isinstance(analise_aplicada, dict)
        and analise_aplicada.get("tipo") == "reconciliacao"
        and any((p.get("linhas_verificadas") or 0) > 0 for p in analise_aplicada.get("planilhas") or [])
    ):
        total_linhas_verif = sum(p.get("linhas_verificadas") or 0 for p in analise_aplicada.get("planilhas") or [])
        rotulo_decl = "abstenção" if estado == "ABSTENCAO" else "aproximação fundamentada"
        estado = "EVIDENCIA_DIRETA"
        lacuna = ""
        ajustes.insert(
            0,
            f"O modelo declarou {rotulo_decl}, mas o sistema já reconciliou {total_linhas_verif} linha(s) da planilha "
            "contra as regras extraídas do documento; o estado foi corrigido para evidência direta (veja a seção "
            "\"Reconciliação em lote\" e os Desvios Materiais).",
        )
    elif estado == "EVIDENCIA_DIRETA" and not conferidas:
        estado = "APROXIMACAO_FUNDAMENTADA"
        ajustes.append(
            "O modelo declarou evidência direta, mas nenhum trecho da Base Normativa foi localizado "
            "literalmente nos documentos consultados; o estado foi rebaixado para aproximação fundamentada."
        )
        lacuna = lacuna or "Nenhum trecho citado como fundamento foi localizado literalmente nos documentos consultados."
    elif estado == "APROXIMACAO_FUNDAMENTADA" and not lacuna:
        ajustes.append("O modelo declarou aproximação fundamentada sem nomear a lacuna que a torna imprecisa.")
    if nao_localizadas:
        n = len(nao_localizadas)
        ajustes.append(
            f"{n} trecho{'s' if n > 1 else ''} citado{'s' if n > 1 else ''} pelo modelo não "
            f"{'foram localizados' if n > 1 else 'foi localizado'} literalmente nos documentos consultados; confira na fonte."
        )

    relacao: List[ItemRelacao] = []
    vistos = set()
    for arquivo, pagina, conferido in (
        [(e.arquivo, e.pagina, e.verificacao.situacao in ("conferido", "local_corrigido")) for e in base]
        + [(d.arquivo, d.pagina, d.verificacao.situacao in ("conferido", "local_corrigido"))
           for d in desvios if d.verificacao.situacao != "sem_trecho" and d.arquivo]
    ):
        chave = (arquivo, pagina)
        if chave in vistos:
            continue
        vistos.add(chave)
        relacao.append(ItemRelacao(arquivo=arquivo, pagina=pagina, conferido=conferido))

    return ParecerVerificado(
        estado=estado, estado_declarado=estado_decl,
        parecer=modelo.parecer.strip(), lacuna=lacuna,
        base_normativa=base, desvios_materiais=desvios, relacao_evidencias=relacao,
        ajustes=ajustes, referencias_nao_evidenciadas=refs,
        vigencia=vigencia.como_dict() if vigencia is not None else None,
        normas_do_acervo=normas.como_dict() if normas is not None else None,
        analise=analise_aplicada, origem="modelo",
    )


TEXTO_SEM_DOCUMENTO_PERTINENTE = (
    "Nenhum documento do acervo indexado atingiu o limiar de relevância para esta pergunta. "
    "Sem trecho que sustente uma resposta, o sistema se abstém em vez de responder a partir "
    "de conhecimento externo ao acervo."
)


TEXTO_AUDITORIA_SEM_DOCUMENTOS = (
    "Esta auditoria não tem documentos importados. A consulta só usa os documentos da "
    "própria auditoria, então, sem nenhum, o sistema se abstém em vez de responder a "
    "partir de documentos de outras auditorias ou de conhecimento externo."
)


def parecer_sem_documentos(
    referencias_nao_evidenciadas: Optional[List[str]] = None,
    auditoria_vazia: bool = False,
) -> ParecerVerificado:
    """
    Abstenção emitida pelo próprio sistema, sem chamar o modelo (REC-2).

    Antes a busca devolvia sempre k=10 trechos, por mais irrelevantes que
    fossem, e o modelo era chamado de qualquer jeito: abster-se dependia de ele
    reconhecer sozinho que nada daquilo servia.

    `auditoria_vazia` (REC-9): a auditoria não tem documento nenhum — não houve
    busca, e o texto diz isso em vez de falar em limiar de relevância.
    """
    refs = list(referencias_nao_evidenciadas or [])
    onde = "nos documentos desta auditoria" if auditoria_vazia else "no acervo indexado"
    desvios = [
        DesvioVerificado(
            tipo="CITACAO_INEXISTENTE",
            descricao=f"Citação inexistente na base documental fornecida: \"{ref}\" não consta {onde}.",
            verificacao=Localizacao(situacao="sem_trecho"),
            origem="sistema",
        )
        for ref in refs
    ]
    return ParecerVerificado(
        estado="ABSTENCAO", estado_declarado=None,
        parecer=TEXTO_AUDITORIA_SEM_DOCUMENTOS if auditoria_vazia else TEXTO_SEM_DOCUMENTO_PERTINENTE,
        lacuna=(
            "Nenhum documento foi importado nesta auditoria." if auditoria_vazia
            else "A base documental indexada não contém trecho pertinente à pergunta."
        ),
        desvios_materiais=desvios, referencias_nao_evidenciadas=refs, origem="sistema",
    )


def parecer_bloqueado_rbac(
    perfil: str,
    bloqueados: List[str],
    referencias_nao_evidenciadas: Optional[List[str]] = None,
) -> ParecerVerificado:
    """
    Abstenção emitida pelo sistema quando o perfil RBAC ativo não tem permissão
    para ler os documentos necessários (GOV-4, Fase 5). Nunca chama o modelo nem
    vaza conteúdo dos documentos bloqueados.
    """
    refs = list(referencias_nao_evidenciadas or [])
    lista = ", ".join(bloqueados)
    texto = (
        f"Acesso restrito pelo controle de acesso (RBAC): o perfil ativo '{perfil}' "
        f"não possui permissão para consultar o(s) documento(s) do escopo ({lista}). "
        "Nenhum conteúdo protegido foi entregue ao modelo; o sistema se abstém."
    )
    return ParecerVerificado(
        estado="ABSTENCAO",
        estado_declarado=None,
        parecer=texto,
        lacuna=f"Documento(s) bloqueado(s) pelo perfil '{perfil}': {lista}.",
        ajustes=[
            f"Controle de acesso (RBAC): {len(bloqueados)} documento(s) bloqueado(s) para o perfil '{perfil}' ({lista})."
        ],
        referencias_nao_evidenciadas=refs,
        origem="sistema",
    )


# ---------------------------------------------------------------- markdown


def _encurtar(texto: str, limite: int = MAX_CARACTERES_TRECHO) -> str:
    texto = re.sub(r"\s+", " ", texto or "").strip()
    return texto if len(texto) <= limite else texto[: limite - 1].rstrip() + "…"


def _sufixo(loc: Localizacao) -> str:
    if loc.situacao == "conferido":
        return " · trecho conferido no documento"
    if loc.situacao == "local_corrigido":
        return " · trecho conferido no documento; referência corrigida"
    if loc.situacao == "nao_localizado":
        return " · trecho não localizado no documento"
    return ""


def _local(arquivo: Optional[str], pagina: Optional[int]) -> str:
    if not arquivo:
        return ""
    return f"{arquivo} — Página {pagina}" if pagina else arquivo


def _trecho_exibido(trecho_citado: Optional[str], loc: Localizacao) -> str:
    # Conferido: mostra o texto do DOCUMENTO, não a cópia do modelo.
    if loc.situacao in ("conferido", "local_corrigido") and loc.trecho_localizado:
        return _encurtar(loc.trecho_localizado)
    return _encurtar(trecho_citado or "")


def renderizar_markdown(p: ParecerVerificado) -> str:
    """As 4 seções que a tela, o laudo e a reexecução leem, montadas do parecer verificado."""
    linhas: List[str] = ["## Parecer", "", p.parecer or "(o modelo não redigiu a conclusão)", ""]
    estado = f"**Estado da evidência:** {ROTULO_ESTADO[p.estado]}"
    if p.estado_declarado and p.estado_declarado != p.estado:
        estado += f" (o modelo declarou {ROTULO_ESTADO.get(p.estado_declarado, p.estado_declarado)})"
    linhas.append(estado)
    if p.lacuna:
        linhas += ["", f"**Lacuna:** {p.lacuna}"]
    if p.ajustes:
        linhas += ["", "> **Verificação automática:**"]
        linhas += [f"> - {a}" for a in p.ajustes]

    linhas += ["", "## Base Normativa", ""]
    if p.base_normativa:
        for e in p.base_normativa:
            item = f"- {_local(e.arquivo, e.pagina)}: “{_trecho_exibido(e.trecho_citado, e.verificacao)}”"
            if e.fundamento:
                item += f" — {e.fundamento}"
            linhas.append(item + _sufixo(e.verificacao))
    else:
        linhas.append("Nenhum trecho do acervo foi citado como fundamento.")

    linhas += ["", "## Desvios Materiais", ""]
    if p.desvios_materiais:
        for d in p.desvios_materiais:
            item = f"- **{ROTULO_DESVIO[d.tipo]}:** {d.descricao}"
            if d.trecho_citado:
                local = _local(d.arquivo, d.pagina)
                item += f" — {local}: “{_trecho_exibido(d.trecho_citado, d.verificacao)}”" if local else \
                    f" — “{_trecho_exibido(d.trecho_citado, d.verificacao)}”"
            elif d.arquivo:
                # Sem trecho não há o que conferir: a página que o modelo
                # declarou não é mostrada como se fosse evidência (um desvio de
                # "lacuna" é justamente a AUSÊNCIA de algo no documento).
                item += f" — {d.arquivo}"
            linhas.append(item + _sufixo(d.verificacao))
    else:
        linhas.append("Nenhum desvio material identificado.")

    linhas += ["", "## Relação de Evidências", ""]
    if p.relacao_evidencias:
        for r in p.relacao_evidencias:
            linhas.append(f"- {_local(r.arquivo, r.pagina)}" + ("" if r.conferido else " (trecho não localizado; conferir)"))
    else:
        linhas.append("Nenhuma evidência documental sustenta este parecer.")

    if p.analise:
        from ai_engine.analises import secao_da_analise

        linhas += secao_da_analise(p.analise)

    return "\n".join(linhas).strip()


def _item_rascunho(item: dict) -> str:
    texto = str(item.get("arquivo") or "")
    if "pagina" in item:
        texto += f" — Página {item['pagina']}"
    if "trecho_citado" in item:
        texto += f": “{item['trecho_citado']}"
    if "fundamento" in item:
        texto += f"” — {item['fundamento']}"
    return texto


def _desvio_rascunho(item: dict) -> str:
    tipo = item.get("tipo")
    if tipo not in ROTULO_DESVIO:
        return ""
    texto = f"**{ROTULO_DESVIO[tipo]}:** {item.get('descricao') or ''}"
    if "arquivo" not in item:
        return texto
    arquivo = item.get("arquivo") or ""
    if arquivo:
        texto += f" — {arquivo}"
    pagina = item.get("pagina")
    if arquivo and isinstance(pagina, int) and pagina > 0:
        texto += f" — Página {pagina}"
    trecho = item.get("trecho_citado") or ""
    if trecho:
        texto += f": “{trecho}"
    return texto


_ROTULO_AVALIACAO = {"EVIDENCIADA": "evidenciada", "NAO_EVIDENCIADA": "não evidenciada", "NAO_APLICAVEL": "não aplicável"}


def _avaliacao_rascunho(item: dict) -> str:
    texto = str(item.get("id") or "")
    situacao = item.get("situacao")
    if situacao not in _ROTULO_AVALIACAO:
        return texto
    texto += f" — {_ROTULO_AVALIACAO[situacao]}"
    if "justificativa" in item:
        texto += f": {item.get('justificativa') or ''}"
    return texto


def renderizar_rascunho(dados: dict) -> str:
    """
    Markdown do parecer AINDA EM GERAÇÃO, a partir do JSON parcial, na ordem em
    que o modelo gera (`SCHEMA_PARECER`): os trechos, os desvios e só então a
    conclusão.

    Só acrescenta texto no fim conforme o JSON cresce (cada versão é prefixo da
    seguinte), porque a tela revela o stream por acréscimo. Não tem verificação
    nem Relação de Evidências: isso só existe no parecer final, que substitui o
    rascunho quando o stream termina (e volta a pôr o Parecer no topo).
    """
    if not isinstance(dados, dict):
        return ""
    # Diferencial #5: as avaliações das exigências vêm antes de tudo (a ordem do esquema da análise).
    previas = []
    if "avaliacoes" in dados:
        previas.append("## Exigências verificadas\n")
        for item in dados.get("avaliacoes") or []:
            if isinstance(item, dict) and item.get("id"):
                previas.append("\n- " + _avaliacao_rascunho(item))
        previas.append("\n\n")
    if "base_normativa" not in dados:
        return "".join(previas[:-1]) if previas else ""
    partes = previas + ["## Base Normativa\n"]
    for item in dados.get("base_normativa") or []:
        if isinstance(item, dict):
            partes.append("\n- " + _item_rascunho(item))
    if "desvios_materiais" in dados:
        partes.append("\n\n## Desvios Materiais\n")
        for item in dados.get("desvios_materiais") or []:
            if isinstance(item, dict):
                partes.append("\n- " + _desvio_rascunho(item))
    if "parecer" in dados:
        partes.append(f"\n\n## Parecer\n\n{dados.get('parecer') or ''}")
    if dados.get("estado") in ROTULO_ESTADO:
        partes.append(f"\n\n**Estado da evidência:** {ROTULO_ESTADO[dados['estado']]}")
    if dados.get("lacuna"):
        partes.append(f"\n\n**Lacuna:** {dados['lacuna']}")
    return "".join(partes)


class Rascunho:
    """
    Acompanha a geração em JSON e devolve, a cada pedaço, só o texto novo do
    rascunho em markdown (o que a tela vai acrescentar). Quando o novo rascunho
    não estende o anterior (raro: valor de enum ainda incompleto, escape
    partido), espera o próximo pedaço em vez de mandar texto que a tela não
    tem como desfazer.
    """

    def __init__(self) -> None:
        self.bruto = ""
        self.emitido = ""

    def alimentar(self, pedaco: str) -> str:
        if not pedaco:
            return ""
        self.bruto += pedaco
        try:
            dados = parse_partial_json(self.bruto)
        except Exception:
            return ""
        texto = renderizar_rascunho(dados) if isinstance(dados, dict) else ""
        if len(texto) > len(self.emitido) and texto.startswith(self.emitido):
            novo = texto[len(self.emitido):]
            self.emitido = texto
            return novo
        return ""


# ---------------------------------------------------------------- síntese


def interpretar_saida(bruto: str) -> Tuple[Optional[ParecerModelo], Optional[str]]:
    """
    JSON do modelo → `ParecerModelo`. Devolve também um aviso quando foi preciso
    recuperar um JSON incompleto (geração cortada no teto de tokens).
    """
    texto = (bruto or "").strip()
    aviso = None
    try:
        dados = json.loads(texto)
    except Exception:
        try:
            dados = parse_partial_json(texto)
        except Exception:
            dados = None
        aviso = "A saída do modelo veio incompleta; o parecer foi montado com o que chegou a ser gerado."
    if not isinstance(dados, dict):
        return None, "A saída do modelo não veio no formato estruturado."

    def lista(chave):
        valor = dados.get(chave)
        return [x for x in valor if isinstance(x, dict)] if isinstance(valor, list) else []

    def inteiro(valor) -> int:
        try:
            return int(valor)
        except (TypeError, ValueError):
            return 0

    modelo = ParecerModelo(
        parecer=str(dados.get("parecer") or ""),
        estado=str(dados.get("estado") or ""),
        lacuna=str(dados.get("lacuna") or ""),
        base_normativa=[
            ItemBaseModelo(arquivo=str(i.get("arquivo") or ""), pagina=inteiro(i.get("pagina")),
                           trecho_citado=str(i.get("trecho_citado") or ""), fundamento=str(i.get("fundamento") or ""))
            for i in lista("base_normativa")
        ],
        desvios_materiais=[
            DesvioModelo(tipo=str(i.get("tipo") or "LACUNA"), descricao=str(i.get("descricao") or ""),
                         arquivo=str(i.get("arquivo") or ""), pagina=inteiro(i.get("pagina")),
                         trecho_citado=str(i.get("trecho_citado") or ""))
            for i in lista("desvios_materiais")
        ],
        extras={k: v for k, v in dados.items() if k not in _CAMPOS_DO_PARECER},
    )
    return modelo, aviso


_CAMPOS_DO_PARECER = {"parecer", "estado", "lacuna", "base_normativa", "desvios_materiais"}


def _metadados(mensagem) -> Dict[str, Any]:
    meta = getattr(mensagem, "response_metadata", None) or {}
    return {k: meta[k] for k in ("prompt_eval_count", "eval_count", "done_reason") if k in meta}


def finalizar_sintese(
    bruto: str,
    cortada: bool,
    contexto: List[TrechoContexto],
    referencias_nao_evidenciadas: Optional[List[str]],
    aviso_corte: str = "",
    metadados: Optional[Dict[str, Any]] = None,
    pergunta: Optional[str] = None,
    vigencia: Optional[ContextoVigencia] = None,
    normas: Optional[NormasDoAcervo] = None,
    analise: Optional[Dict[str, Any]] = None,
) -> ResultadoSintese:
    """Interpreta, confere e renderiza a saída do modelo. Determinística: mesma saída → mesmo parecer."""
    modelo, aviso = interpretar_saida(bruto)
    if modelo is None:
        # Sem JSON não há o que conferir. Mostra o que veio, dizendo que não foi conferido.
        texto = (bruto or "").strip() or "(o modelo não retornou texto)"
        markdown = f"{texto}\n\n> **Verificação automática:** {aviso} Nada neste texto foi conferido contra os documentos."
        return ResultadoSintese(markdown + (aviso_corte if cortada else ""), None, bruto, cortada, metadados or {})

    parecer = verificar_parecer(modelo, contexto, referencias_nao_evidenciadas, pergunta, vigencia, normas, analise)
    if aviso:
        parecer.ajustes.insert(0, aviso)
    markdown = renderizar_markdown(parecer) + (aviso_corte if cortada else "")
    return ResultadoSintese(markdown, parecer, bruto, cortada, metadados or {})


def sintetizar(
    llm,
    mensagens,
    contexto: List[TrechoContexto],
    referencias_nao_evidenciadas: Optional[List[str]] = None,
    aviso_corte: str = "",
    formato: Optional[Dict[str, Any]] = None,
    pergunta: Optional[str] = None,
    vigencia: Optional[ContextoVigencia] = None,
    normas: Optional[NormasDoAcervo] = None,
    analise: Optional[Dict[str, Any]] = None,
) -> ResultadoSintese:
    """Chamada síncrona ao modelo com saída restrita ao esquema, já conferida e renderizada."""
    resposta = llm.invoke(mensagens, format=formato or SCHEMA_PARECER)
    bruto = resposta.content if hasattr(resposta, "content") else str(resposta)
    meta = _metadados(resposta)
    return finalizar_sintese(bruto, meta.get("done_reason") == "length", contexto,
                             referencias_nao_evidenciadas, aviso_corte, meta, pergunta, vigencia, normas, analise)


