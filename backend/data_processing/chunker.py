"""
Construcao dos documentos-pai do Parent Document Retriever.

Tres defeitos da auditoria sao corrigidos aqui.

CHK-1 -- tamanho do documento-pai.
    A especificacao pede 1.500-2.000 tokens; o indice media 217 (mediana),
    nenhum dos 327 documentos-pai dentro da faixa. A causa registrada na
    auditoria era `length_function=len`, que mede caracteres e nao tokens --
    verdade, mas nao era a restricao que estava mordendo. O gargalo real era
    outro: cada pagina do PDF virava um Document separado, e o splitter roda
    POR documento. Nenhum pai podia passar do tamanho de uma pagina, qualquer
    que fosse o `chunk_size`. Mediana de pagina = 776 chars = exatamente a
    mediana dos pais.
    Por isso as paginas passaram a ser concatenadas num texto continuo por
    arquivo antes do fatiamento, com marcador de pagina embutido para nao
    perder a rastreabilidade. E o mesmo motivo pelo qual o projeto usa PDR:
    uma clausula no inicio de um edital rege disposicoes paginas adiante
    (PROJECT_CONTEXT.md, secao 1), e cortar no fim da pagina separava as duas.

CHK-2 -- fronteiras normativas.
    Os separadores eram os default do RecursiveCharacterTextSplitter
    (paragrafo, linha, espaco), cegos a "Art.", "CLAUSULA", "§". Apenas 0,9%
    dos pais comecavam em fronteira normativa. Agora a lista de separadores
    tenta cortar em Capitulo > Titulo > Secao > Clausula > Artigo > Paragrafo >
    inciso > alinea antes de cair em paragrafo/linha/espaco.

CHK-3 -- fragmentos degenerados.
    14,1% dos pais eram inuteis para busca ("FIM" com 3 caracteres,
    "REFERENCIAS" com 11). Nao havia filtro de tamanho minimo antes do
    `add_documents`. Agora o resto pequeno e fundido no chunk anterior em vez
    de virar um documento proprio, e o que sobrar abaixo do minimo so e
    descartado se o arquivo tiver outro chunk aproveitavel -- documento
    legitimamente curto continua sendo indexado.
"""

import os
import re
from typing import List, Optional

from langchain_community.docstore.document import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from core.config import settings
from data_processing.metadata_extractor import extrair_metadados_documento
from data_processing.ner_masking import anonimizar_paginas, anonimizar_texto
from data_processing.rbac import classificar_nivel_acesso
from data_processing.token_utils import count_tokens

# Marcador de pagina embutido no texto. Serve a dois propositos: manter a
# citacao por pagina depois que as paginas passaram a ser concatenadas, e dar
# ao LLM a referencia explicita de onde cada trecho veio.
RE_PAGE_HEADER = re.compile(r"---\s*\[Documento:\s*(.+?)\s*\|\s*P[áa]gina:\s*(\d+)\]\s*---")


def page_header(nome_arquivo: str, pagina: int) -> str:
    return f"--- [Documento: {nome_arquivo} | Página: {pagina}] ---"


# Ordem = prioridade de corte (CHK-2). Lookahead para que o cabecalho da
# unidade normativa fique NO INICIO do chunk seguinte, e nao no fim do anterior.
NORMATIVE_SEPARATORS = [
    r"\n(?=\s*CAP[IÍ]TULO\s+[IVXLCDM\d])",
    r"\n(?=\s*T[IÍ]TULO\s+[IVXLCDM\d])",
    r"\n(?=\s*SE[CÇ][AÃ]O\s+[IVXLCDM\d])",
    r"\n(?=\s*SUBSE[CÇ][AÃ]O\s+[IVXLCDM\d])",
    r"\n(?=\s*CL[AÁ]USULA\s)",
    r"\n(?=\s*Art\.?\s*\d)",
    r"\n(?=\s*Artigo\s+\d)",
    r"\n(?=\s*§\s*\d)",
    r"\n(?=\s*Par[áa]grafo\s+[ÚUúu]nico)",
    r"\n(?=\s*Anexo\s+[IVXLCDM\d])",
    r"\n(?=\s*[IVXLCDM]{1,6}\s*[-–—.)]\s)",  # incisos
    r"\n(?=\s*[a-z]\)\s)",                    # alineas
    r"\n(?=---\s*\[Documento:)",              # fronteira de pagina
    r"\n\n",
    r"\n",
    r"(?<=\. )",
    r" ",
    r"",
]


def get_parent_splitter() -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.PARENT_CHUNK_SIZE,
        chunk_overlap=settings.PARENT_CHUNK_OVERLAP,
        length_function=count_tokens,
        separators=NORMATIVE_SEPARATORS,
        is_separator_regex=True,
    )


def get_child_splitter() -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=settings.CHILD_CHUNK_SIZE,
        chunk_overlap=settings.CHILD_CHUNK_OVERLAP,
        length_function=count_tokens,
        separators=NORMATIVE_SEPARATORS,
        is_separator_regex=True,
    )


def _sem_cabecalhos(texto: str) -> str:
    """Texto util do chunk, sem os marcadores de pagina (para medir tamanho)."""
    return RE_PAGE_HEADER.sub("", texto).strip()


def _mesclar_degenerados(chunks: List[str], min_chars: int) -> List[str]:
    """
    CHK-3: resto pequeno vira cauda do chunk anterior, nao documento proprio.

    Descartar direto perderia texto. Fundir preserva o conteudo e ainda melhora
    o contexto do vizinho, que e o ponto do documento-pai.
    """
    if not chunks:
        return []

    mesclados: List[str] = []
    for c in chunks:
        if mesclados and len(_sem_cabecalhos(c)) < min_chars:
            mesclados[-1] = f"{mesclados[-1]}\n{c}"
        else:
            mesclados.append(c)

    # O primeiro chunk nao tem anterior para receber a fusao: funde para frente.
    while len(mesclados) > 1 and len(_sem_cabecalhos(mesclados[0])) < min_chars:
        mesclados[1] = f"{mesclados[0]}\n{mesclados[1]}"
        mesclados.pop(0)

    aproveitaveis = [c for c in mesclados if len(_sem_cabecalhos(c)) >= min_chars]

    # Documento legitimamente curto (um termo de uma pagina, um despacho) nao
    # pode sumir do indice so por ser curto -- so filtra quando sobra algo.
    if not aproveitaveis:
        com_conteudo = [c for c in mesclados if _sem_cabecalhos(c)]
        return com_conteudo[:1]

    return aproveitaveis


def construir_documentos_pai(
    paginas,
    nome_arquivo: str,
    metadados_extra: Optional[dict] = None,
    nivel_acesso: Optional[str] = None,
    anonimizar: Optional[bool] = None,
) -> List[Document]:
    """
    Recebe as paginas extraidas (`ocr_pipeline.PaginaExtraida`) e devolve os
    documentos-pai prontos para o `add_documents` do retriever.

    Os pais sao construidos aqui, e nao pelo `parent_splitter` do
    ParentDocumentRetriever, justamente porque ele fatia um Document por vez e
    e isso que prendia o tamanho do pai ao tamanho da pagina (CHK-1).

    Etapa 7 (GOV-4): aplica pseudo-anonimização LGPD (quando ativa e ainda não
    aplicada nas páginas) e grava o metadado `nivel_acesso` para RBAC nativo
    no ChromaDB.
    """
    paginas = [p for p in paginas if p.texto and p.texto.strip()]
    if not paginas:
        return []

    deve_anonimizar = settings.LGPD_ANONYMIZATION_ENABLED if anonimizar is None else bool(anonimizar)
    ja_anonimizado = bool(metadados_extra and "lgpd_anonimizado" in metadados_extra)
    meta_lgpd: dict = {}
    if deve_anonimizar and not ja_anonimizado:
        paginas, rel_lgpd = anonimizar_paginas(paginas, ativo=True)
        meta_lgpd = rel_lgpd.como_metadados()

    blocos = [f"{page_header(nome_arquivo, p.numero)}\n{p.texto.strip()}" for p in paginas]
    texto_continuo = "\n\n".join(blocos)
    texto_cru = "\n\n".join(p.texto.strip() for p in paginas)

    # ING-4 + vigencia: extraidos uma vez sobre o documento inteiro, porque a
    # evidencia (titulo, preambulo, clausula de vigencia) raramente esta na
    # mesma pagina que virou o chunk.
    meta_documento = extrair_metadados_documento(texto_cru, nome_arquivo)
    if meta_lgpd:
        meta_documento.update(meta_lgpd)
    if metadados_extra:
        meta_documento.update(metadados_extra)

    # GOV-4 (RBAC): classificação determinística de acesso (escalar no ChromaDB).
    if "nivel_acesso" not in meta_documento or nivel_acesso is not None:
        qtd_pii = int(meta_documento.get("lgpd_entidades_mascaradas", 0) or 0)
        meta_documento["nivel_acesso"] = classificar_nivel_acesso(
            texto_cru,
            tipo_documento=str(meta_documento.get("tipo_documento", "")),
            qtd_pii=qtd_pii,
            nivel_explicito=nivel_acesso,
            filename=nome_arquivo,
        )

    chunks = get_parent_splitter().split_text(texto_continuo)
    chunks = _mesclar_degenerados(chunks, settings.MIN_PARENT_CHARS)

    origem_por_pagina = {p.numero: p.origem for p in paginas}
    docs: List[Document] = []
    pagina_corrente = paginas[0].numero

    for chunk in chunks:
        marcadas = [int(m.group(2)) for m in RE_PAGE_HEADER.finditer(chunk)]
        comeca_no_meio = not RE_PAGE_HEADER.match(chunk.lstrip())
        pagina_de_entrada = pagina_corrente
        if marcadas:
            cobertas = set(marcadas)
            # Chunk que comeca antes do primeiro marcador herda a pagina em
            # que o chunk anterior parou.
            if comeca_no_meio:
                cobertas.add(pagina_corrente)
            pagina_corrente = marcadas[-1]
        else:
            cobertas = {pagina_corrente}

        # BUG-CHK-4: o metadado ja herdava a pagina de entrada, mas o TEXTO
        # nao. Um pai cortado no meio da pagina 4 comecava direto no conteudo,
        # sem marcador; o modelo so via "Pagina: 5" e "Pagina: 6" e respondia
        # que a pagina 4 nao estava no contexto -- enquanto a API a devolvia
        # como fonte. O marcador reemitido faz o texto dizer o mesmo que o
        # metadado.
        if comeca_no_meio:
            chunk = f"{page_header(nome_arquivo, pagina_de_entrada)}\n{chunk.lstrip()}"

        paginas_cobertas = sorted(cobertas)
        origens = {origem_por_pagina.get(n, "nativo") for n in paginas_cobertas}

        metadata = dict(meta_documento)
        metadata.update({
            "nome_arquivo": nome_arquivo,
            # `pagina`/`page` continuam apontando para a primeira pagina do
            # trecho: e o que a citacao usa e o que `get_documents_by_page`
            # espera. `paginas` guarda o intervalo completo agora que um pai
            # pode atravessar paginas.
            "pagina": paginas_cobertas[0],
            "page": paginas_cobertas[0],
            "paginas": ",".join(str(n) for n in paginas_cobertas),
            "pagina_inicial": paginas_cobertas[0],
            "pagina_final": paginas_cobertas[-1],
            "origem_texto": "misto" if len(origens) > 1 else origens.pop(),
            "tokens": count_tokens(chunk),
        })
        docs.append(Document(page_content=chunk, metadata=metadata))

    return docs


def extrair_paginas_txt(texto: str):
    """
    ING-5: extrai páginas lógicas de um arquivo TXT.

    - Se o TXT contém quebras explícitas de página (`\\f`, form-feed padrão de
      editores e `pdftotext`), cada bloco vira uma página numerada (1, 2, 3...).
    - Sem `\\f`, o arquivo permanece como página lógica 1 (não fabricamos
      números de página inexistentes), e os chunks recebem o intervalo exato de
      linhas (`linha_inicial`, `linha_final`) em `construir_documentos_pai_de_texto`.
    """
    from data_processing.ocr_pipeline import PaginaExtraida

    if not texto or not texto.strip():
        return [], "vazio"

    if "\f" in texto:
        blocos = [b.strip() for b in texto.split("\f") if b.strip()]
        paginas = [
            PaginaExtraida(numero=idx, texto=bloco, origem="nativo")
            for idx, bloco in enumerate(blocos, start=1)
        ]
        return paginas, "form_feed"

    return [PaginaExtraida(numero=1, texto=texto.strip(), origem="nativo")], "unica"


def _atribuir_linhas_txt(docs: List[Document], texto_original: str) -> None:
    """Rastreia `linha_inicial` e `linha_final` (base 1) de cada pai gerado de um TXT (ING-5)."""
    linhas_orig = texto_original.splitlines()
    if not linhas_orig:
        return
    # Mapa de busca sequencial sobre texto normalizado para suportar sobreposição.
    cursor = 0
    total = len(linhas_orig)
    for doc in docs:
        corpo = _sem_cabecalhos(doc.page_content)
        linhas_chunk = [ln.strip() for ln in corpo.splitlines() if ln.strip()]
        if not linhas_chunk:
            doc.metadata["linha_inicial"] = 1
            doc.metadata["linha_final"] = total
            continue

        primeira, ultima = linhas_chunk[0][:60], linhas_chunk[-1][:60]
        # Permite recuar por causa do overlap entre pais.
        busca_ini = max(0, cursor - 40)
        ini = None
        for idx in range(busca_ini, total):
            if primeira and primeira in linhas_orig[idx]:
                ini = idx + 1
                break
        if ini is None:
            ini = min(cursor + 1, total)

        fim = ini
        for idx in range(ini - 1, total):
            if ultima and ultima in linhas_orig[idx]:
                fim = idx + 1
                if idx >= ini - 1 and (fim - ini + 1) >= max(1, len(linhas_chunk) // 2):
                    break
        doc.metadata["linha_inicial"] = ini
        doc.metadata["linha_final"] = max(ini, fim)
        cursor = max(cursor, fim - 1)


def construir_documentos_pai_de_texto(
    texto: str,
    nome_arquivo: str,
    metadados_extra: Optional[dict] = None,
    nivel_acesso: Optional[str] = None,
    anonimizar: Optional[bool] = None,
) -> List[Document]:
    """Mesma construcao para fontes TXT, com suporte a paginacao por `\\f` e rastreio de linhas (ING-5)."""
    paginas, modo_paginacao = extrair_paginas_txt(texto)
    if not paginas:
        return []
    extras = dict(metadados_extra or {})
    extras.setdefault("paginacao_txt", modo_paginacao)
    docs = construir_documentos_pai(
        paginas,
        nome_arquivo,
        metadados_extra=extras,
        nivel_acesso=nivel_acesso,
        anonimizar=anonimizar,
    )
    texto_ref = "\n".join(p.texto for p in paginas)
    if (settings.LGPD_ANONYMIZATION_ENABLED if anonimizar is None else bool(anonimizar)):
        texto_ref = anonimizar_texto(texto_ref, ativo=True).texto
    _atribuir_linhas_txt(docs, texto_ref)
    return docs


def inject_audit_metadata(
    docs: list,
    filename: str = None,
    nivel_acesso: Optional[str] = None,
    anonimizar: Optional[bool] = None,
) -> list:
    """
    Compatibilidade para chamadores que ainda entregam uma lista de Documents
    ja fatiada. Preenche os metadados reais (ING-4), anonimizacao LGPD e
    classificacao RBAC (GOV-4) e o cabecalho de pagina.
    """
    if not docs:
        return docs

    deve_anonimizar = settings.LGPD_ANONYMIZATION_ENABLED if anonimizar is None else bool(anonimizar)
    from data_processing.ner_masking import MapaPseudonimos

    mapa = MapaPseudonimos()
    if deve_anonimizar:
        for doc in docs:
            if getattr(doc, "page_content", None):
                doc.page_content = anonimizar_texto(doc.page_content, mapa=mapa, ativo=True).texto

    nome = os.path.basename(filename) if filename else "Desconhecido"
    texto_completo = "\n\n".join(d.page_content for d in docs if getattr(d, "page_content", None))
    meta_documento = extrair_metadados_documento(texto_completo, nome)
    if deve_anonimizar:
        tipos = sorted(mapa.entidades_distintas.keys())
        meta_documento.update({
            "lgpd_anonimizado": True,
            "lgpd_entidades_mascaradas": mapa.total_entidades_distintas,
            "lgpd_ocorrencias_mascaradas": mapa.total_ocorrencias,
            "lgpd_tipos_mascarados": ",".join(tipos),
        })
    meta_documento["nivel_acesso"] = classificar_nivel_acesso(
        texto_completo,
        tipo_documento=str(meta_documento.get("tipo_documento", "")),
        qtd_pii=int(meta_documento.get("lgpd_entidades_mascaradas", 0) or 0),
        nivel_explicito=nivel_acesso,
        filename=nome,
    )

    for doc in docs:
        if not hasattr(doc, "metadata") or doc.metadata is None:
            doc.metadata = {}

        origem = doc.metadata.get("source", filename or "Desconhecido")
        nome_doc = os.path.basename(origem) if origem != "Desconhecido" else nome
        pagina = doc.metadata.get("pagina", doc.metadata.get("page", "Desconhecida"))

        doc.metadata.update(meta_documento)
        doc.metadata.update({"nome_arquivo": nome_doc, "pagina": pagina})

        if pagina != "Desconhecida":
            header = page_header(nome_doc, pagina)
            if not doc.page_content.startswith(header):
                doc.page_content = f"{header}\n{doc.page_content}"
    return docs
