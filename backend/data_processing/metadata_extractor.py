"""
Extracao deterministica de metadados de auditoria (ING-4) e do schema de
vigencia temporal (diferencial #2).

O que havia antes: `inject_audit_metadata` carimbava `jurisdicao="BR"`,
`ano_fiscal="2024"` e `tipo_documento="edital"` em TODO documento indexado --
os tres valores fixos no codigo. Confirmado nos 1.101 vetores do indice: um
unico valor distinto para cada um dos tres campos. Metadado constante nao
filtra nada; era enfeite que dava aparencia de rastreabilidade sem sustentar
nenhuma consulta.

Duas regras guiam este modulo:

1. **Nada de LLM aqui.** Decisao registrada em PROJECT_CONTEXT.md, secao 7
   (06/09/2026): quando o comportamento e critico para precisao, a verificacao
   e em codigo. Metadado errado e pior que metadado ausente, porque contamina
   filtro de busca silenciosamente.

2. **"indeterminado" e resposta valida.** Trocar constante falsa por outra
   constante falsa nao corrigiria o ING-4. Quando o texto nao permite decidir,
   o campo diz que nao foi possivel decidir -- e a Etapa 3 (abstencao) tem em
   que se apoiar.

O schema de vigencia existe para o diferencial #2: um RAG generico trata todo
documento como igualmente atual e responde sobre uma norma revogada com a
mesma confianca de uma vigente. Os campos abaixo sao o que permite aplicar a
versao certa da norma a data da transacao auditada -- o que
`data_processing/vigencia.py` e `vigencia_acervo.py` fazem desde 17/11/2026,
calculando a situacao NA CONSULTA (o `status_vigencia` gravado aqui e uma foto
do dia da ingestao). Foram gravados na reindexacao da Etapa 1 porque mudar
schema de metadado depois obrigaria a reindexar tudo de novo; `data_revogacao`
veio depois e, para o que ja estava indexado, o registro a recalcula do
cabecalho.
"""

import json
import re
import unicodedata
from typing import Optional

INDETERMINADO = "indeterminado"

MESES = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
}

# Os nomes acima estao sem acento (a consulta e feita depois de `_sem_acento`),
# mas o TEXTO do documento traz "marco" com cedilha. Usar as chaves cruas nas
# expressoes regulares fazia "15 de março de 2020" nao ser reconhecido como
# data -- achado ao validar o diferencial #2, em que a data da revogacao do
# corpus cai em marco. Aqui o mes de marco aceita as duas grafias.
MESES_RE = "|".join("mar[cç]o" if mes == "marco" else mes for mes in MESES)

# --- Tipo de documento -------------------------------------------------------
# Ordem importa: o primeiro padrao que casar vence, do mais especifico para o
# mais generico.
PADROES_TIPO = [
    ("acordao", r"\bac[oó]rd[aã]o\s+n?[ºo°.]?\s*[\d.]+|\bplen[aá]rio\b"),
    ("lei", r"\blei\s+(?:federal\s+|estadual\s+|municipal\s+|complementar\s+)?n?[ºo°.]?\s*[\d.]+"),
    ("decreto", r"\bdecreto(?:-lei)?\s+n?[ºo°.]?\s*[\d.]+"),
    ("instrucao_normativa", r"\binstru[cç][aã]o\s+normativa\b|\bIN\s+n[ºo°]\s*\d"),
    ("resolucao", r"\bresolu[cç][aã]o\s+(?:\w+\s+)?n?[ºo°.]?\s*[\d.]+"),
    # COBIT/ITIL de fora de proposito: citar um framework nao faz do documento
    # uma norma tecnica -- praticamente todo material sobre governanca os cita.
    ("norma_tecnica", r"\bNBC\s+(?:TA|PA|TG|TSC|TI)\s*\d|\bISO\s*/?\s*(?:IEC\s*)?\d{3,}"),
    ("portaria", r"\bportaria\s+n?[ºo°.]?\s*[\d.]+"),
    ("edital", r"\bedital\s+(?:de\s+)?(?:licita[cç][aã]o|preg[aã]o|concorr[eê]ncia|tomada)|\bedital\s+n?[ºo°.]?\s*[\d.]+"),
    ("termo_de_compromisso", r"\btermo\s+de\s+compromisso\b"),
    # O numero nao vem colado na palavra: "CONTRATO ADMINISTRATIVO Nº 045/2024",
    # "CONTRATO DE PRESTAÇÃO DE SERVIÇOS Nº 12". Tambem cobre o separador de
    # nome de arquivo ("CONTRATO_045_2024.pdf").
    ("contrato", r"\bcontrato\b[^\n]{0,40}?[ºo°._\s-]\s*\d|\bCL[AÁ]USULA\s+(?:PRIMEIRA|SEGUNDA|D[EÉ]CIMA)\b"),
    ("relatorio_auditoria", r"\brelat[oó]rio\s+de\s+auditoria\b|\bparecer\s+dos?\s+auditor"),
]

# --- Jurisdicao --------------------------------------------------------------
PADROES_JURISDICAO = [
    ("federal", r"\buni[aã]o\s+federal\b|\bgoverno\s+federal\b|\blei\s+federal\b|\brep[uú]blica\s+federativa\b|\btribunal\s+de\s+contas\s+da\s+uni[aã]o\b|\bTCU\b|\bdi[aá]rio\s+oficial\s+da\s+uni[aã]o\b|\bDOU\b"),
    ("estadual", r"\bgoverno\s+do\s+estado\b|\bestado\s+de\s+[A-Z]|\bassembleia\s+legislativa\b|\btribunal\s+de\s+contas\s+do\s+estado\b|\bTCE\b|\bsecretaria\s+de\s+estado\b"),
    ("municipal", r"\bprefeitura\s+municipal\b|\bmunic[ií]pio\s+de\b|\bc[aâ]mara\s+municipal\b|\btribunal\s+de\s+contas\s+do\s+munic[ií]pio\b"),
    ("distrital", r"\bdistrito\s+federal\b|\bGDF\b"),
]

# --- Normas citadas ----------------------------------------------------------
RE_NORMAS = re.compile(
    r"\b(?:Lei(?:\s+Complementar)?|Decreto(?:-Lei)?|Resolu[cç][aã]o|Instru[cç][aã]o\s+Normativa|"
    r"Portaria|Ac[oó]rd[aã]o|S[uú]mula|Medida\s+Provis[oó]ria)"
    r"(?:\s+[A-ZÇÃÕ]{2,10})?"                 # orgao opcional: CFC, CVM, TCU
    r"\s*n?[ºo°.]?\s*(\d{1,3}(?:\.\d{3})*(?:/\d{2,4})?)",
    re.IGNORECASE,
)
RE_NBC = re.compile(r"\bNBC\s+(?:TA|PA|TG|TSC|TI)\s*\d+(?:\s*\(R\d\))?", re.IGNORECASE)

# --- Datas -------------------------------------------------------------------
RE_DATA_EXTENSO = re.compile(
    r"(\d{1,2})\s*[ºo°]?\s+de\s+(" + MESES_RE + r")\s+de\s+(\d{4})",
    re.IGNORECASE,
)
RE_DATA_NUMERICA = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")

# --- Vigencia ----------------------------------------------------------------
# Revogacao PASSIVA ("revogado pela Lei X") -- o documento em si foi revogado.
# A forma ativa ("fica revogada a Lei Y") revoga OUTRA norma e nao diz nada
# sobre a vigencia deste documento, por isso nao entra aqui.
RE_REVOGACAO_PASSIVA = re.compile(
    r"\brevogad[ao]s?\s+(?:expressamente\s+)?pel[ao]\s+(.{3,100})", re.IGNORECASE | re.DOTALL
)
RE_VIGOR_PUBLICACAO = re.compile(
    r"entra\s+em\s+vigor\s+na\s+data\s+(?:de\s+)?(?:sua\s+)?publica[cç][aã]o", re.IGNORECASE
)
RE_VIGOR_DATA = re.compile(
    r"entra\s+em\s+vigor\s+(?:em|a\s+partir\s+de)\s+([^.;\n]{3,60})", re.IGNORECASE
)
RE_VIGENCIA_ATE = re.compile(
    r"vig[eê]ncia\s+(?:at[eé]|encerra(?:-se|r[aá])?\s+em)\s+([^.;\n]{3,60})|"
    r"v[aá]lid[ao]\s+at[eé]\s+([^.;\n]{3,60})", re.IGNORECASE
)
RE_PUBLICACAO = re.compile(
    r"publicad[ao]\s+(?:no\s+[^,\n]{3,40},?\s+)?(?:em\s+)?"
    r"(\d{1,2}\s*[ºo°]?\s+de\s+(?:" + MESES_RE + r")\s+de\s+\d{4}|\d{1,2}/\d{1,2}/\d{4})",
    re.IGNORECASE,
)

# Data que faz parte do proprio titulo da norma: "LEI Nº 14.133, DE 1º DE ABRIL
# DE 2021". Sem esta ancora, pegar "a primeira data do documento" confunde data
# de publicacao com qualquer data citada no corpo -- num contrato, por exemplo,
# a unica data costuma ser o fim da vigencia.
RE_NORMA_DATADA = re.compile(
    r"(?:Lei|Decreto(?:-Lei)?|Resolu[cç][aã]o|Portaria|Instru[cç][aã]o\s+Normativa|Medida\s+Provis[oó]ria)"
    r"[^,\n]{0,60},\s*de\s+(\d{1,2}\s*[ºo°]?\s+de\s+(?:" + MESES_RE + r")\s+de\s+\d{4})",
    re.IGNORECASE,
)

# --- Exercicio / ano fiscal --------------------------------------------------
RE_EXERCICIO = re.compile(
    r"exerc[ií]cio\s+(?:social\s+|financeiro\s+)?(?:de\s+|findo\s+em\s+[^,]{0,30}de\s+)?(\d{4})|"
    r"\bcompet[eê]ncia\s+(?:de\s+)?(\d{4})\b|"
    r"demonstra[cç][oõ]es\s+cont[aá]beis\s+(?:do\s+exerc[ií]cio\s+)?(?:de\s+)?(\d{4})",
    re.IGNORECASE,
)


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ASCII", "ignore").decode("ASCII")


def _iso(dia: int, mes: int, ano: int) -> Optional[str]:
    if not (1 <= mes <= 12 and 1 <= dia <= 31 and 1900 <= ano <= 2200):
        return None
    return f"{ano:04d}-{mes:02d}-{dia:02d}"


def parse_data(trecho: str) -> Optional[str]:
    """Primeira data reconhecivel no trecho, em ISO (AAAA-MM-DD)."""
    if not trecho:
        return None

    m = RE_DATA_EXTENSO.search(trecho)
    if m:
        mes = MESES.get(_sem_acento(m.group(2)).lower())
        if mes:
            return _iso(int(m.group(1)), mes, int(m.group(3)))

    m = RE_DATA_NUMERICA.search(trecho)
    if m:
        return _iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    return None


CABECALHO_CHARS = 600


def detectar_tipo_documento(texto: str, filename: str = "") -> str:
    """
    Classifica o documento pelo que ele DECLARA ser, nao pelo que ele cita.

    Um edital que se apoia na Lei 14.133/2021 nao e uma lei, mas varrer o texto
    inteiro de uma vez classificava assim: o padrao de "lei" casava com a
    citacao no corpo antes de o padrao de "edital" ser testado. Documento
    juridico declara seu tipo no titulo, entao o cabecalho (nome do arquivo +
    inicio do texto) e consultado primeiro; so se nada casar ali a busca se
    estende ao corpo.
    """
    for alvo in (f"{filename}\n{texto[:CABECALHO_CHARS]}", texto[:8000]):
        candidatos = []
        for ordem, (tipo, padrao) in enumerate(PADROES_TIPO):
            m = re.search(padrao, alvo, re.IGNORECASE)
            if m:
                candidatos.append((m.start(), ordem, tipo))
        if candidatos:
            # Vence quem aparece primeiro no texto: o titulo antecede as
            # citacoes. "EDITAL ... Nº 12/2024 ... conforme Lei nº 14.133/2021"
            # e um edital, ainda que o padrao de "lei" tambem case mais adiante.
            # Empate de posicao cai na ordem de especificidade de PADROES_TIPO.
            return min(candidatos)[2]
    return INDETERMINADO


def detectar_jurisdicao(texto: str) -> str:
    alvo = texto[:8000]
    for jurisdicao, padrao in PADROES_JURISDICAO:
        if re.search(padrao, alvo, re.IGNORECASE):
            return jurisdicao
    return INDETERMINADO


def extrair_normas_citadas(texto: str, limite: int = 30) -> list:
    """Normas referenciadas no texto. Alimenta o ceticismo ativo (diferencial #5)."""
    achados = []
    for m in RE_NORMAS.finditer(texto):
        achados.append(re.sub(r"\s+", " ", m.group(0)).strip())
    for m in RE_NBC.finditer(texto):
        achados.append(re.sub(r"\s+", " ", m.group(0)).strip())

    vistos = {}
    for a in achados:
        chave = _sem_acento(a).lower()
        if chave not in vistos:
            vistos[chave] = a
    return list(vistos.values())[:limite]


def detectar_ano_fiscal(texto: str) -> str:
    m = RE_EXERCICIO.search(texto)
    if m:
        for g in m.groups():
            if g:
                return g
    return INDETERMINADO


# Inicio da parte articulada de um documento normativo ou contratual. O aviso
# de que o DOCUMENTO foi revogado vem no cabecalho, antes dela; "(Revogado pela
# Lei X)" dentro de um artigo diz que aquele dispositivo foi revogado, nao a norma.
RE_INICIO_ESTRUTURA = re.compile(
    r"^\s*(?:Art(?:igo)?\.?\s*\d|CL[AÁ]USULA\b|CAP[ÍI]TULO\b|SE[ÇC][ÃA]O\b|T[ÍI]TULO\b)",
    re.IGNORECASE | re.MULTILINE,
)
# Sem estrutura reconhecivel, so o comeco do texto conta como cabecalho.
CABECALHO_SEM_ESTRUTURA = 800


def ocorrencias(regex, texto: str):
    """
    Todas as ocorrências de `regex`, inclusive as que começam dentro da janela de
    outra. `finditer` não serve para os avisos de vigência: o grupo
    `.{3,100}` engole até 100 caracteres, e um segundo "Revogada pela..." dentro
    deles ficava invisível.
    """
    pos = 0
    while True:
        m = regex.search(texto, pos)
        if m is None:
            return
        yield m
        pos = m.start() + 1


def _revogacao_do_documento(amostra: str):
    """
    Primeiro aviso de revogacao PASSIVA que vale para o documento inteiro: o que
    aparece antes da primeira estrutura articulada. Um aviso mais adiante e
    tratado como revogacao parcial e ignorado -- marcar um documento vigente
    como revogado por causa de um artigo e o erro que o diferencial #2 existe
    para evitar, e `indeterminado` e resposta valida.
    """
    estrutura = RE_INICIO_ESTRUTURA.search(amostra)
    limite = estrutura.start() if estrutura else CABECALHO_SEM_ESTRUTURA
    for m in ocorrencias(RE_REVOGACAO_PASSIVA, amostra):
        if m.start() < limite:
            return m
    return None


def extrair_vigencia(texto: str) -> dict:
    """
    Schema de vigencia temporal (diferencial #2).

    Conservador de proposito: so afirma "revogado" ou uma data de fim quando o
    texto diz isso explicitamente. Na duvida devolve `indeterminado`, porque
    tratar norma revogada como vigente (ou o contrario) e exatamente o erro que
    o diferencial #2 existe para evitar.
    """
    amostra = texto[:20000]

    data_publicacao = ""
    for regex in (RE_PUBLICACAO, RE_NORMA_DATADA):
        m = regex.search(amostra)
        if m:
            data_publicacao = parse_data(m.group(1)) or ""
            if data_publicacao:
                break

    vigencia_inicio = ""
    if RE_VIGOR_PUBLICACAO.search(amostra):
        vigencia_inicio = data_publicacao
    else:
        m = RE_VIGOR_DATA.search(amostra)
        if m:
            vigencia_inicio = parse_data(m.group(1)) or ""

    vigencia_fim = ""
    m = RE_VIGENCIA_ATE.search(amostra)
    if m:
        vigencia_fim = parse_data(m.group(1) or m.group(2) or "") or ""

    status = INDETERMINADO
    revogado_por = ""
    data_revogacao = ""
    m = _revogacao_do_documento(amostra)
    if m:
        # A norma revogadora e extraida com o mesmo reconhecedor de normas usado
        # no resto do modulo. Recortar "ate o primeiro ponto" truncava o numero,
        # porque numero de norma tem ponto de milhar: "Resolucao CFC no 1.599/2020"
        # virava "Resolucao CFC no 1".
        referencia = extrair_normas_citadas(m.group(1), limite=1)
        revogado_por = referencia[0] if referencia else re.sub(r"\s+", " ", m.group(1)[:60]).strip()
        status = "revogado"
        # Quando o proprio documento diz QUANDO foi revogado ("...pela Resolucao
        # CFC no 1.599/2020, publicada em 15 de marco de 2020"), a data fica
        # gravada: sem ela so ha o ano do numero da norma revogadora, e uma
        # transacao do mesmo ano nao teria como ser decidida. So a primeira
        # frase conta -- a data de outra frase do documento nao e desta revogacao.
        primeira_frase = re.split(r"\.(?=\s|$)", m.group(1), maxsplit=1)[0]
        data_revogacao = parse_data(primeira_frase) or ""
    elif vigencia_inicio:
        status = "vigente"

    return {
        "data_publicacao": data_publicacao,
        "vigencia_inicio": vigencia_inicio,
        "vigencia_fim": vigencia_fim,
        "status_vigencia": status,
        "revogado_por": revogado_por,
        "data_revogacao": data_revogacao,
    }


def extrair_metadados_documento(texto: str, filename: str = "") -> dict:
    """
    Metadados no nivel do DOCUMENTO (nao da pagina): tipo, jurisdicao, exercicio,
    vigencia e normas citadas. Recebe o texto completo porque a evidencia costuma
    estar no preambulo e no fecho, nao na pagina que virou o chunk.

    Todos os valores sao escalares nao-nulos: o Chroma rejeita metadado com
    None ou com estrutura aninhada, e as normas citadas viajam como JSON.
    """
    normas = extrair_normas_citadas(texto)
    meta = {
        "tipo_documento": detectar_tipo_documento(texto, filename),
        "jurisdicao": detectar_jurisdicao(texto),
        "ano_fiscal": detectar_ano_fiscal(texto),
        "normas_citadas": json.dumps(normas, ensure_ascii=False),
        "qtd_normas_citadas": len(normas),
    }
    meta.update(extrair_vigencia(texto))
    return meta
