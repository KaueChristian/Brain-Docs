"""
O documento inteiro, dispositivo por dispositivo: a base comum dos diferenciais
#1 (completude), #4 (reconciliacao e comparacao documento-vs-documento) e #5
(exigencias nao evidenciadas).

A busca (`vector_ops.recuperar_documentos`) entrega os k documentos-pai mais
relevantes; o que estes diferenciais precisam e o contrario: TODO o texto de um
arquivo, em ordem, cortado nas unidades que a auditoria cita (artigo, paragrafo,
clausula, secao numerada), cada uma com a pagina em que esta. Varrer so o top-k
seria exatamente o defeito que o #1 existe para corrigir.

O texto vem do proprio indice (os documentos-pai do docstore), e nao de uma nova
leitura do PDF: e o mesmo texto que o modelo le e contra o qual as citacoes sao
conferidas, e o PDF escaneado nao precisa passar pelo OCR de novo. Os pais se
sobrepoem (PARENT_CHUNK_OVERLAP), entao cada pagina e remontada juntando os
pedacos dela pela sobreposicao.

Este modulo nao sabe de LLM nem de parecer. `documento_da_unidade` devolve a
unidade no formato de documento-pai (com o marcador de pagina), para entrar no
contexto do modelo e na conferencia das citacoes como qualquer trecho recuperado.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Collection, Dict, List, Optional, Tuple

from langchain_core.documents import Document

from data_processing.chunker import RE_PAGE_HEADER, page_header

# Onde começa uma unidade: os separadores normativos do chunker (CHK-2), mais a
# seção numerada de relatório ("1. OPINIÃO", "2 - BASE PARA OPINIÃO"), que
# documento-modelo e relatório de auditoria usam no lugar de artigo e cláusula.
_INICIO_DE_UNIDADE = re.compile(
    r"^\s*(?:"
    r"CAP[IÍ]TULO\s+[IVXLCDM\d]|T[IÍ]TULO\s+[IVXLCDM\d]|SE[CÇ][AÃ]O\s+[IVXLCDM\d]|SUBSE[CÇ][AÃ]O\s+[IVXLCDM\d]"
    r"|CL[AÁ]USULA\s|Art\.?\s*\d|Artigo\s+\d|§\s*\d|Par[áa]grafo\s+[ÚUúu]nico|Anexo\s+[IVXLCDM\d]"
    r"|\d{1,2}(?:\.\d{1,2})*\s*[.)\-–]\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2}"
    r")",
)
# O que abre uma SEÇÃO (e não um artigo dentro dela).
_RE_TITULO_DE_SECAO = re.compile(
    r"^\s*(?:CL[AÁ]USULA\s|CAP[IÍ]TULO\s|T[IÍ]TULO\s|SE[CÇ][AÃ]O\s|ANEXO\s|\d{1,2}(?:\.\d{1,2})*\s*[.)\-–]\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2})"
)
# Linha de título: só maiúsculas (e o que acompanha título), sem ponto final.
_RE_SO_TITULO = re.compile(r"^[^a-zà-ÿ]{3,140}$")
# Unidade longa sem separador é cortada em frases, para o achado apontar a frase e não a página.
MAX_CARACTERES_UNIDADE = 1200
_RE_FIM_DE_FRASE = re.compile(r"(?<=[.;:])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ§])")
# Sobreposição mínima para juntar dois pedaços da mesma página.
_SOBREPOSICAO_MINIMA = 40


@dataclass
class Unidade:
    """Um dispositivo do documento (artigo, parágrafo, cláusula, seção), com a página onde começa."""
    arquivo: str
    pagina: int
    texto: str                       # sem marcador de página, espaços normalizados
    ordem: int                       # posição no documento (0, 1, 2...)
    paginas: List[int] = field(default_factory=list)
    rotulo: str = ""                 # "Art. 5º", "CLÁUSULA QUINTA - DA GARANTIA", "2. BASE PARA OPINIÃO"
    # O texto com os marcadores de página, quando a unidade atravessa páginas:
    # é o que permite localizar cada parte dela na página certa.
    texto_marcado: str = ""

    @property
    def chave(self) -> Tuple[str, int]:
        return self.arquivo, self.ordem

    def como_dict(self) -> Dict[str, Any]:
        return {"arquivo": self.arquivo, "pagina": self.pagina, "paginas": list(self.paginas),
                "ordem": self.ordem, "rotulo": self.rotulo, "texto": self.texto}


# ---------------------------------------------------------------- texto por página


def _normalizar_espacos(texto: str) -> str:
    """Espaços colapsados, linhas aparadas: o que o splitter pode ter mexido entre dois pais."""
    linhas = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in (texto or "").split("\n")]
    return "\n".join(ln for ln in linhas if ln)


def _juntar(a: str, b: str) -> str:
    """`a` + `b` sem repetir a sobreposição entre o fim de `a` e o começo de `b`."""
    if not a:
        return b
    if not b or b in a:
        return a
    if a in b:
        return b
    # A sobreposição do splitter é longa (centenas de tokens): procura o começo
    # de `b` dentro de `a` e confere que dali até o fim de `a` é o começo de `b`.
    sonda = b[:_SOBREPOSICAO_MINIMA]
    pos = a.find(sonda)
    while pos >= 0:
        resto = a[pos:]
        if b.startswith(resto):
            return a + b[len(resto):]
        pos = a.find(sonda, pos + 1)
    return f"{a}\n{b}"


def _sobreposicao(a: str, b: str) -> int:
    """Tamanho da sobreposição entre o fim de `a` e o começo de `b` (0 se não há)."""
    if not a or not b:
        return 0
    if b in a:
        return len(b)
    sonda = b[:_SOBREPOSICAO_MINIMA]
    pos = a.find(sonda)
    while pos >= 0:
        resto = a[pos:]
        if b.startswith(resto):
            return len(resto)
        pos = a.find(sonda, pos + 1)
    return 0


def _montar_pagina(pedacos: List[str]) -> str:
    """
    Junta os pedaços de uma página que vieram de pais diferentes.

    A ordem dos pais no disco não é a do documento: o encadeamento é refeito
    pela sobreposição — começa pelo pedaço cujo começo não está no fim de
    nenhum outro, e segue sempre pelo pedaço que mais se sobrepõe ao que já foi
    montado.
    """
    restantes = []
    for p in pedacos:
        p = _normalizar_espacos(p)
        if p and not any(p in q for q in restantes):
            restantes = [q for q in restantes if q not in p] + [p]
    if not restantes:
        return ""
    if len(restantes) == 1:
        return restantes[0]

    def e_continuacao(p: str) -> bool:
        return any(q is not p and _sobreposicao(q, p) > 0 for q in restantes)

    inicio = next((p for p in restantes if not e_continuacao(p)), restantes[0])
    texto = inicio
    restantes = [p for p in restantes if p is not inicio]
    while restantes:
        melhor = max(restantes, key=lambda p: _sobreposicao(texto, p))
        texto = _juntar(texto, melhor)
        restantes = [p for p in restantes if p is not melhor]
    return texto


def _pedacos_por_pagina(conteudo: str) -> List[Tuple[int, str]]:
    marcas = list(RE_PAGE_HEADER.finditer(conteudo or ""))
    saida = []
    for i, m in enumerate(marcas):
        fim = marcas[i + 1].start() if i + 1 < len(marcas) else len(conteudo)
        saida.append((int(m.group(2)), conteudo[m.end():fim]))
    if not marcas and (conteudo or "").strip():
        saida.append((1, conteudo))
    return saida


def textos_por_pagina(pais: List[Document]) -> Dict[int, str]:
    """O texto de cada página do arquivo, remontado dos documentos-pai dele."""
    por_pagina: Dict[int, List[str]] = {}
    for pai in pais:
        for pagina, texto in _pedacos_por_pagina(pai.page_content or ""):
            por_pagina.setdefault(pagina, []).append(texto)
    return {p: _montar_pagina(pedacos) for p, pedacos in sorted(por_pagina.items())}


# ---------------------------------------------------------------- unidades


_RE_ROTULO_DISPOSITIVO = re.compile(r"(Art\.?\s*\d+\s*[ºo°]?|Artigo\s+\d+|§\s*\d+\s*[ºo°]?|Par[áa]grafo\s+[ÚUúu]nico)")


def _rotulo(texto: str) -> str:
    linhas = [ln.strip() for ln in texto.split("\n") if ln.strip()]
    primeira = linhas[0] if linhas else ""
    m = _RE_ROTULO_DISPOSITIVO.match(primeira)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    # "CAPÍTULO I - DO OBJETO" seguido do "Art. 1º": o dispositivo é o artigo, no capítulo.
    if len(linhas) > 1 and _e_titulo(primeira):
        m = _RE_ROTULO_DISPOSITIVO.match(linhas[1])
        if m:
            return f"{re.sub(r'\s+', ' ', m.group(1)).strip()} ({primeira[:80]})"
    return primeira[:120]


def _e_titulo(texto: str) -> bool:
    """Unidade que é só um título ("CAPÍTULO III - DA VIGÊNCIA E DAS SANÇÕES", "1. OPINIÃO")."""
    t = texto.strip()
    # "2024." ou "R$ 1.000,00" sozinhos numa linha não são título: precisa de uma palavra em maiúsculas.
    return "\n" not in t and bool(_RE_SO_TITULO.match(t)) and bool(re.search(r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{3}", t))


def _cortar_longa(texto: str) -> List[str]:
    if len(texto) <= MAX_CARACTERES_UNIDADE:
        return [texto]
    partes, atual = [], ""
    for frase in _RE_FIM_DE_FRASE.split(texto):
        if atual and len(atual) + len(frase) + 1 > MAX_CARACTERES_UNIDADE:
            partes.append(atual)
            atual = frase
        else:
            atual = f"{atual} {frase}".strip() if atual else frase
    if atual:
        partes.append(atual)
    return partes


def _blocos_da_pagina(texto: str) -> List[str]:
    """Linhas agrupadas em blocos: um bloco começa em cada linha que abre um dispositivo."""
    blocos: List[List[str]] = []
    for linha in texto.split("\n"):
        if not blocos or _INICIO_DE_UNIDADE.match(linha) or (_e_titulo(linha) and blocos and not _e_titulo("\n".join(blocos[-1]))):
            blocos.append([linha])
        else:
            blocos[-1].append(linha)
    return ["\n".join(b).strip() for b in blocos if "".join(b).strip()]


def _texto_limpo(texto: str) -> str:
    return re.sub(r"\s+", " ", RE_PAGE_HEADER.sub(" ", texto)).strip()


def unidades_do_texto(arquivo: str, paginas: Dict[int, str]) -> List[Unidade]:
    """
    Corta o texto (por página) em unidades.

    - Um bloco que não abre dispositivo no topo de uma página continua o último
      da página anterior: o artigo que passa de uma página para a outra é UMA
      unidade, com as duas páginas.
    - Título solto ("CAPÍTULO III - DA VIGÊNCIA") é prefixo da unidade seguinte,
      para que ela carregue o assunto do capítulo.
    """
    brutas: List[Dict[str, Any]] = []  # {"partes": [(pagina, texto)]}
    for pagina in sorted(paginas):
        for i, bloco in enumerate(_blocos_da_pagina(paginas[pagina])):
            continua = (i == 0 and brutas and not _INICIO_DE_UNIDADE.match(bloco) and not _e_titulo(bloco.split("\n")[0]))
            if continua:
                brutas[-1]["partes"].append((pagina, bloco))
            else:
                brutas.append({"partes": [(pagina, bloco)]})

    # Título solto vira prefixo do próximo bloco — mas não de outro título de
    # seção: "MINUTA DE CONTRATO" seguido de "CLÁUSULA PRIMEIRA" esconderia a
    # cláusula dentro do preâmbulo (achado do teste da comparação, 21/11/2026).
    fundidas: List[Dict[str, Any]] = []
    pendente: Optional[Dict[str, Any]] = None
    for b in brutas:
        so_texto = " ".join(t for _, t in b["partes"])
        if len(b["partes"]) == 1 and _e_titulo(b["partes"][0][1]) and len(so_texto) <= 140:
            if pendente is not None:
                fundidas.append(pendente)
            pendente = b
            continue
        if pendente is not None and _RE_TITULO_DE_SECAO.match(b["partes"][0][1]):
            fundidas.append(pendente)
            pendente = None
        if pendente is not None:
            (p0, t0), = pendente["partes"]
            (p1, t1) = b["partes"][0]
            if p0 == p1:
                b = {"partes": [(p1, f"{t0}\n{t1}")] + b["partes"][1:]}
            else:
                b = {"partes": [(p0, t0)] + b["partes"]}
            pendente = None
        fundidas.append(b)
    if pendente is not None:
        fundidas.append(pendente)

    unidades: List[Unidade] = []
    for b in fundidas:
        partes = b["partes"]
        if len(partes) == 1:
            pagina, texto = partes[0]
            rotulo = _rotulo(texto)
            for pedaco in _cortar_longa(_normalizar_espacos(texto)):
                unidades.append(Unidade(
                    arquivo=arquivo, pagina=pagina, paginas=[pagina], texto=_texto_limpo(pedaco),
                    ordem=len(unidades), rotulo=rotulo,
                    texto_marcado=f"{page_header(arquivo, pagina)}\n{pedaco}",
                ))
        else:
            marcado = "\n".join(f"{page_header(arquivo, p)}\n{t}" for p, t in partes)
            paginas_u = sorted({p for p, _ in partes})
            unidades.append(Unidade(
                arquivo=arquivo, pagina=partes[0][0], paginas=paginas_u,
                texto=_texto_limpo(marcado), ordem=len(unidades), rotulo=_rotulo(partes[0][1]),
                texto_marcado=marcado,
            ))
    return [u for u in unidades if u.texto]


# ---------------------------------------------------------------- acervo


def _docstore():
    from data_processing import vector_ops
    return vector_ops._store


def _carimbo(pasta: str) -> Tuple[int, int]:
    try:
        entradas = [e for e in os.scandir(pasta) if e.name.endswith(".json")]
    except FileNotFoundError:
        return 0, 0
    return len(entradas), max((e.stat().st_mtime_ns for e in entradas), default=0)


_cache: Dict[str, Any] = {"carimbo": None, "por_arquivo": {}, "metas": {}}


def _carimbo_docstore(docstore):
    """REC-5: usa o contador em memória `docstore.versao` em O(1) em vez de `os.scandir` O(n)."""
    if hasattr(docstore, "versao"):
        return ("v", id(docstore), docstore.versao)
    return _carimbo(docstore.path)


def _carregar(docstore) -> None:
    carimbo = _carimbo_docstore(docstore)
    if _cache["carimbo"] == carimbo:
        return
    pais: Dict[str, List[Document]] = {}
    metas: Dict[str, Dict[str, Any]] = {}
    itens = docstore.todos_itens() if hasattr(docstore, "todos_itens") else [
        (chave, docstore.mget([chave])[0]) for chave in list(docstore.yield_keys())
    ]
    for _, doc in itens:
        nome = ((doc.metadata if doc else None) or {}).get("nome_arquivo")
        if not nome:
            continue
        pais.setdefault(nome, []).append(doc)
        metas.setdefault(nome, dict(doc.metadata or {}))
    _cache.update(carimbo=carimbo, metas=metas,
                  por_arquivo={n: unidades_do_texto(n, textos_por_pagina(ps)) for n, ps in pais.items()})


def unidades_do_arquivo(arquivo: str) -> List[Unidade]:
    """As unidades do arquivo, em ordem; [] se ele não está no índice."""
    _carregar(_docstore())
    return list(_cache["por_arquivo"].get(arquivo, []))


def arquivos_indexados(
    escopo: Optional[Collection[str]] = None,
    perfil_acesso: Optional[str] = None,
) -> List[str]:
    """Os arquivos com texto no índice (os da auditoria e autorizados pelo RBAC), em ordem alfabética."""
    from data_processing.ingest_control import nomes_em_indexacao
    from data_processing.rbac import documento_permitido, validar_perfil

    perfil = validar_perfil(perfil_acesso)
    _carregar(_docstore())
    ocultos = nomes_em_indexacao()
    return sorted(
        n for n in _cache["por_arquivo"]
        if n not in ocultos
        and (escopo is None or n in escopo)
        and (perfil is None or documento_permitido(_cache["metas"].get(n), perfil))
    )


def arquivos_bloqueados_rbac(
    escopo: Optional[Collection[str]] = None,
    perfil_acesso: Optional[str] = None,
) -> List[str]:
    """Arquivos indexados no recorte cujo nível de acesso bloqueia `perfil_acesso`."""
    from data_processing.ingest_control import nomes_em_indexacao
    from data_processing.rbac import documento_permitido, validar_perfil

    perfil = validar_perfil(perfil_acesso)
    if perfil is None:
        return []
    _carregar(_docstore())
    ocultos = nomes_em_indexacao()
    return sorted(
        n for n in _cache["por_arquivo"]
        if n not in ocultos
        and (escopo is None or n in escopo)
        and not documento_permitido(_cache["metas"].get(n), perfil)
    )


def metadados_do_arquivo(arquivo: str) -> Dict[str, Any]:
    _carregar(_docstore())
    return dict(_cache["metas"].get(arquivo, {}))


def documento_da_unidade(u: Unidade, meta: Optional[Dict[str, Any]] = None) -> Document:
    """A unidade como documento-pai: com o marcador de página e os metadados do arquivo."""
    metadata = dict(meta if meta is not None else metadados_do_arquivo(u.arquivo))
    metadata.update({
        "nome_arquivo": u.arquivo, "pagina": u.pagina, "page": u.pagina,
        "paginas": ",".join(str(p) for p in (u.paginas or [u.pagina])),
        "pagina_inicial": min(u.paginas or [u.pagina]), "pagina_final": max(u.paginas or [u.pagina]),
        "unidade": u.ordem, "rotulo": u.rotulo,
    })
    return Document(page_content=u.texto_marcado or f"{page_header(u.arquivo, u.pagina)}\n{u.texto}", metadata=metadata)


# ---------------------------------------------------------------- palavras (comum a #1, #4 e #5)


def sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ASCII", "ignore").decode("ASCII").lower()


# Sufixos do português, do mais longo ao mais curto. Não é um lematizador: é o
# bastante para "garantia"/"garantias"/"garantido", "sanção"/"sanções" e
# "fiscalização"/"fiscal" caírem no mesmo radical, sem dicionário.
#
# "-ização" perde só o "-ação" ("fiscalização" -> "fiscaliz", o mesmo de
# "fiscalizar"/"fiscalizado"): tirar o "-iz" também a juntava a "fiscal" e
# "fiscais", e "obrigações fiscais" virava ocorrência de "fiscalização".
_SUFIXOS = (
    "amentos", "imentos", "amento", "imento", "mentos", "mento",
    "acoes", "icoes", "acao", "icao", "coes", "cao", "oes", "aes", "ao",
    "idades", "idade", "encias", "encia", "ancias", "ancia", "entes", "ente", "antes", "ante",
    "uais", "ual", "ais", "al", "eis", "ivas", "ivos", "iva", "ivo",
    "ados", "adas", "idos", "idas", "ado", "ada", "ido", "ida",
    "ias", "ia", "ar", "er", "ir", "os", "as", "es", "o", "a", "e", "s",
)
RADICAL_MINIMO = 4


def radical(palavra: str) -> str:
    """Radical da palavra (sem acento, minúscula), com até duas passadas de sufixo."""
    w = sem_acento(palavra)
    for _ in range(2):
        for suf in _SUFIXOS:
            if w.endswith(suf) and len(w) - len(suf) >= RADICAL_MINIMO:
                w = w[: -len(suf)]
                break
        else:
            break
    return w


_RE_PALAVRA = re.compile(r"[^\W_]+")


def palavras(texto: str) -> List[str]:
    return [sem_acento(m.group(0)) for m in _RE_PALAVRA.finditer(texto or "")]


_RE_CORTE_DE_FRASE = re.compile(r"(?<=[.;])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ§])")
# Ponto de abreviatura não fecha frase: "Art. 5º", "Ltda. Auditor", "nº.".
_RE_ABREVIATURA = re.compile(
    r"(?:\b(?:Art|art|Arts|arts|Inc|inc|n|nº|p|pág|Sr|Sra|Dr|Dra|Ltda|Cia|Prof|Exmo)|(?:^|\s)\d{1,2}(?:\.\d{1,2})*)\.$"
)  # ... e o número de seção ("1. OPINIÃO", "2.1. ESCOPO")


def frases(texto: str) -> List[str]:
    """As frases do texto, sem cortar em abreviatura ("Art.", "nº", "Ltda.")."""
    saida: List[str] = []
    for pedaco in _RE_CORTE_DE_FRASE.split(re.sub(r"\s+", " ", texto or "").strip()):
        if saida and _RE_ABREVIATURA.search(saida[-1]):
            saida[-1] = f"{saida[-1]} {pedaco}"
        elif pedaco:
            saida.append(pedaco)
    return saida
