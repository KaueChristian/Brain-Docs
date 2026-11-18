import os
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Collection, Optional, List

from langchain_classic.retrievers import ParentDocumentRetriever
from langchain_community.retrievers import BM25Retriever
from langchain_core.stores import BaseStore
from langchain_core.documents import Document
from langchain_chroma import Chroma

from core.config import settings
from data_processing.chunker import get_child_splitter
from data_processing.coord_store import remover_coordenadas
from data_processing.ingest_control import nomes_em_indexacao
from ai_engine.llm_client import get_embeddings

os.makedirs(settings.CHROMA_PERSIST_DIR, exist_ok=True)
os.makedirs(settings.DATA_DIR, exist_ok=True)

# Store para armazenamento persistente em disco (Documento Pai)
class PersistentDocStore(BaseStore[str, Document]):
    def __init__(self, path: str):
        self.path = path
        os.makedirs(self.path, exist_ok=True)
        
    def mget(self, keys):
        docs = []
        for k in keys:
            fp = os.path.join(self.path, f"{k}.json")
            if os.path.exists(fp):
                with open(fp, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    docs.append(Document(page_content=data.get("page_content", ""), metadata=data.get("metadata", {})))
            else:
                docs.append(None)
        return docs

    def mset(self, key_value_pairs):
        for k, v in key_value_pairs:
            fp = os.path.join(self.path, f"{k}.json")
            with open(fp, "w", encoding="utf-8") as f:
                v_dict = v.dict() if hasattr(v, "dict") else {"page_content": v.page_content, "metadata": v.metadata}
                json.dump(v_dict, f, ensure_ascii=False)

    def mdelete(self, keys):
        for k in keys:
            fp = os.path.join(self.path, f"{k}.json")
            if os.path.exists(fp):
                os.remove(fp)

    def yield_keys(self, prefix=None):
        for f in os.listdir(self.path):
            if f.endswith(".json"):
                yield f[:-5]

_store = PersistentDocStore(settings.PARENT_STORE_DIR)

def get_vector_store() -> Chroma:
    """
    VectorStore ChromaDB persistente.

    REC-1: `hnsw:space` precisa ser declarado explicitamente. Sem ele o Chroma
    usa L2 (distancia euclidiana), que leva em conta a MAGNITUDE do vetor -- e
    magnitude, em embedding de texto, acompanha o comprimento do trecho. Na
    pratica o indice premiava chunks de tamanho parecido com o da pergunta em
    vez dos de significado mais proximo. O nomic-embed-text, como os demais
    modelos de embedding de texto, e treinado com objetivo de similaridade de
    cosseno; a metrica do indice tem de ser a mesma da qual o modelo partiu.

    A mudanca so vale para colecao criada do zero: o `hnsw:space` e gravado na
    criacao e o Chroma ignora o parametro numa colecao que ja existe. Por isso
    a Etapa 1 exige reindexacao, e nao so troca de configuracao.
    """
    return Chroma(
        collection_name="audit_documents",
        embedding_function=get_embeddings(),
        persist_directory=settings.CHROMA_PERSIST_DIR,
        collection_metadata={"hnsw:space": settings.CHROMA_DISTANCE_METRIC},
    )

def get_parent_document_retriever() -> ParentDocumentRetriever:
    """
    Configura e retorna o ParentDocumentRetriever.

    `parent_splitter=None` de proposito: os documentos-pai passaram a ser
    montados em `chunker.construir_documentos_pai`, que concatena as paginas do
    arquivo antes de fatiar. Enquanto o parent_splitter vivia aqui, ele fatiava
    um Document (= uma pagina) por vez, e nenhum pai conseguia ultrapassar o
    tamanho de uma pagina -- a causa real do CHK-1. Cada documento que chega ao
    `add_documents` ja e um pai; ao retriever cabe fatiar os filhos (Chroma
    guarda os embeddings deles) e manter o docstore.
    """
    vectorstore = get_vector_store()
    
    retriever = ParentDocumentRetriever(
        vectorstore=vectorstore,
        docstore=_store,
        child_splitter=get_child_splitter(),
        parent_splitter=None,
        search_kwargs={
            "k": 10
        }
    )
    
    return retriever

def _pais_do_arquivo(docstore, filename: str) -> List[str]:
    """
    IDs dos documentos-pai gravados para `filename`, achados pelo proprio
    docstore e nao pelos filhos. Um pai pode ficar sem nenhum filho no Chroma
    (indexacao interrompida entre o lote de vetores e o de pais, ou filhos ja
    apagados por uma remocao que falhou no meio); procurar so pelos filhos o
    deixaria no disco, e o BM25 continuaria a recuperar o texto dele.
    """
    encontrados: List[str] = []
    for key in list(docstore.yield_keys()):
        doc = docstore.mget([key])[0]
        if doc and (doc.metadata or {}).get("nome_arquivo") == filename:
            encontrados.append(key)
    return encontrados


def purgar_indice(filename: str, vectorstore=None, docstore=None) -> dict:
    """
    Apaga TUDO que o indice guarda de `filename`: fatias filhas (Chroma),
    documentos-pai (docstore) e caixas de coordenadas.

    Serve a dois usos que precisam do mesmo resultado -- reindexar um arquivo
    (limpar a versao anterior) e remover/cancelar um documento --, entao e uma
    funcao so. Diferente da versao anterior, NAO engole excecao: uma purga que
    falha em silencio deixa resto de documento no indice e quem chamou precisa
    saber. Idempotente: rodar de novo sobre um arquivo ja limpo nao faz nada.

    O que e apagado, e em que ordem, importa para quem busca durante a purga:
    fatias primeiro (a busca densa deixa de achar o arquivo), depois os pais, e
    o cache do BM25 por ultimo.
    """
    vectorstore = vectorstore if vectorstore is not None else get_vector_store()
    docstore = docstore if docstore is not None else _store

    pais = set(_pais_do_arquivo(docstore, filename))

    ids = set()
    achados = vectorstore.get(where={"nome_arquivo": filename})
    ids.update(achados.get("ids") or [])
    for m in achados.get("metadatas") or []:
        if m and m.get("doc_id"):
            pais.add(m["doc_id"])

    # Filhos cujo metadado perdeu o nome mas que apontam para um pai do arquivo.
    if pais:
        por_pai = vectorstore.get(where={"doc_id": {"$in": sorted(pais)}})
        ids.update(por_pai.get("ids") or [])

    if ids:
        print(f"[vector_ops] Removendo {len(ids)} fatias do arquivo '{filename}'...")
        vectorstore.delete(ids=sorted(ids))
    if pais:
        print(f"[vector_ops] Removendo {len(pais)} documentos pais do store...")
        docstore.mdelete(sorted(pais))

    # ING-9: as coordenadas seguem os vetores. Deixar as caixas da versao
    # anterior no disco faria o destaque visual apontar para o lugar errado
    # depois de reindexar uma versao diferente do mesmo arquivo -- ou para um
    # documento que o usuario ja removeu.
    remover_coordenadas(filename)
    invalidate_bm25_cache()

    return {"fatias": len(ids), "pais": len(pais)}


def delete_file_from_retriever(retriever, filename: str):
    """
    Limpa a versao anterior de `filename` antes de reindexar. Mantida com a
    assinatura antiga; o trabalho e de `purgar_indice`, que agora propaga erro.
    """
    return purgar_indice(filename, vectorstore=retriever.vectorstore, docstore=retriever.docstore)


# =====================================================================
# BUSCA HÍBRIDA (BM25 + ENSEMBLE) & FILTRO DETERMINÍSTICO DE PÁGINAS
# =====================================================================

_bm25_retriever: Optional[BM25Retriever] = None

def invalidate_bm25_cache():
    """Invalida a instância em cache do BM25Retriever."""
    global _bm25_retriever
    _bm25_retriever = None
    print("[vector_ops] Cache do BM25 invalidado com sucesso.")


# Tokens alfanuméricos, preservando códigos compostos (ex: "1.203/2019", "NBC-TA-240")
_BM25_TOKEN_RE = re.compile(r"[0-9a-z]+(?:[./\-][0-9a-z]+)*")


def bm25_preprocess(text: str) -> List[str]:
    """
    Tokenização do BM25 adequada a documentos jurídicos em português.

    O `default_preprocessing_func` da biblioteca é apenas `text.split()`, o que
    causava dois defeitos comprovados em teste real:

    1. Pontuação grudada no token: o texto "...ING3MARCADOR0115." era indexado
       como o token "ING3MARCADOR0115." (com ponto), então a busca pelo termo
       exato "ING3MARCADOR0115" não casava. Na prática, QUALQUER termo no fim de
       uma frase (número de contrato, artigo, valor) ficava inencontrável.
    2. Sensibilidade a acento e caixa: a consulta "clausula" (como o usuário
       digita) não casava com "CLÁUSULA" no documento, e retornava o doc errado.

    Aqui o texto é normalizado (sem acento, minúsculo) e fatiado em tokens
    alfanuméricos. Códigos compostos são emitidos inteiros E em partes, para que
    tanto "1.203/2019" quanto "1203"/"2019" encontrem o mesmo trecho.
    """
    norm = _normalize_str(text)
    tokens: List[str] = []
    for tok in _BM25_TOKEN_RE.findall(norm):
        tokens.append(tok)
        if any(sep in tok for sep in "./-"):
            tokens.extend(p for p in re.split(r"[./\-]", tok) if p)
    return tokens


def get_bm25_retriever(k: int = 5) -> Optional[BM25Retriever]:
    """
    Retorna ou inicializa o BM25Retriever com os Documentos Pais armazenados em disco.
    Utiliza cache em memória para respostas de baixa latência.

    Cada documento leva o ID do pai no docstore (`Document.id`): é por ele que a
    recuperação junta a pontuação lexical com a densa do mesmo pai (REC-2).
    """
    global _bm25_retriever
    if _bm25_retriever is not None:
        _bm25_retriever.k = k
        return _bm25_retriever

    keys = list(_store.yield_keys())
    if not keys:
        return None

    docs = []
    for key, d in zip(keys, _store.mget(keys)):
        if d and getattr(d, "page_content", None):
            d.id = key
            docs.append(d)
    if not docs:
        return None

    _bm25_retriever = BM25Retriever.from_documents(docs, k=k, preprocess_func=bm25_preprocess)
    return _bm25_retriever


PAGE_REGEX = re.compile(
    r'(?:p[aá]gina|p[aá]g\.?)\s*(?:n[oº°]\.?\s*|n[uú]mero\s*)?(\d+)',
    re.IGNORECASE
)

def detect_page_number(query: str) -> Optional[int]:
    """Extrai o número de página explicitamente citado na pergunta, se houver."""
    match = PAGE_REGEX.search(query)
    if match:
        try:
            return int(match.group(1))
        except ValueError:
            return None
    return None


def _normalize_str(text: str) -> str:
    """Normaliza texto removendo acentos e convertendo para minúsculas."""
    if not text:
        return ""
    return unicodedata.normalize('NFKD', text).encode('ASCII', 'ignore').decode('ASCII').lower()


_RE_PALAVRA = re.compile(r"[a-z0-9]+")

# REC-4: palavras que aparecem no nome de um arquivo mas, numa pergunta, quase
# sempre são uso comum da língua, não referência ao arquivo. "resuma o
# documento" travava o filtro em `documento.pdf`; "nos termos do contrato"
# casaria com "TERMO DE COMPROMISSO...". Um arquivo só é tido como citado
# pelo nome completo ou pelas palavras que o DISTINGUEM dos demais.
_PALAVRAS_GENERICAS_DE_ARQUIVO = {
    "documento", "documentos", "arquivo", "arquivos", "anexo", "anexos", "texto", "pdf", "txt",
    "termo", "termos", "contrato", "contratos", "edital", "editais", "resolucao", "lei", "decreto",
    "portaria", "relatorio", "ata", "parecer", "norma", "normas", "pregao", "eletronico", "versao",
    "final", "copia", "novo", "nova", "de", "da", "do", "das", "dos", "e", "a", "o", "em", "no", "na",
}


_RE_MILHAR = re.compile(r"\b\d{1,3}(?:\.\d{3})+\b")


def _palavras_normalizadas(texto: str) -> List[str]:
    """Palavras sem acento; número com ponto de milhar sai também inteiro ("1.203" -> "1", "203", "1203")."""
    norm = _normalize_str(texto)
    return _RE_PALAVRA.findall(norm) + [m.replace(".", "") for m in _RE_MILHAR.findall(norm)]


def _mencao_de_arquivo(fname: str, palavras_pergunta: List[str], frase_pergunta: str) -> int:
    """
    Força da menção a `fname` na pergunta (0 = não mencionado). Maior = mais
    específica, para desempatar quando dois arquivos casam.

    - nome completo, com extensão ("documento.pdf"), ou o nome sem extensão
      como expressão inteira, desde que não seja uma única palavra genérica;
    - ou TODAS as palavras distintivas do nome (as que não são genéricas: números,
      códigos, nomes próprios) presentes na pergunta — "contrato 045/2024" cita
      `CONTRATO_045_2024.pdf` pelas palavras 045 e 2024.
    """
    nome = _normalize_str(fname)
    palavras_nome = _palavras_normalizadas(os.path.splitext(fname)[0])
    if not palavras_nome:
        return 0
    if nome and nome in _normalize_str(frase_pergunta):
        return 1000 + len(nome)

    frase_nome = " ".join(palavras_nome)
    generico = len(palavras_nome) == 1 and palavras_nome[0] in _PALAVRAS_GENERICAS_DE_ARQUIVO
    if not generico and f" {frase_nome} " in f" {' '.join(palavras_pergunta)} ":
        return 500 + len(frase_nome)

    distintivas = {p for p in palavras_nome if p not in _PALAVRAS_GENERICAS_DE_ARQUIVO and len(p) >= 2}
    if distintivas and distintivas <= set(palavras_pergunta):
        return sum(len(p) for p in distintivas)
    return 0


def detect_filename_mention(query: str, escopo: Optional[Collection[str]] = None) -> Optional[str]:
    """
    Arquivo indexado que a pergunta cita pelo nome, ou None.

    REC-4: a versão anterior aceitava qualquer palavra de 5+ letras do nome do
    arquivo que aparecesse na pergunta. Reproduzido: "resuma o documento" e "o
    que diz a página 3 do documento?" travavam o filtro de página em
    `documento.pdf`, e a página pedida dos outros arquivos sumia do contexto.

    `escopo` (REC-9): só os arquivos da auditoria contam; None = o índice inteiro.
    """
    palavras = _palavras_normalizadas(query)
    if not palavras:
        return None

    ocultos = nomes_em_indexacao()
    nomes = set()
    for k in list(_store.yield_keys()):
        d = _store.mget([k])[0]
        if d and d.metadata and d.metadata.get("nome_arquivo") and d.metadata["nome_arquivo"] not in ocultos:
            nomes.add(d.metadata["nome_arquivo"])
    if escopo is not None:
        nomes &= set(escopo)

    melhor, forca = None, 0
    for fname in sorted(nomes):
        f = _mencao_de_arquivo(fname, palavras, query)
        if f > forca:
            melhor, forca = fname, f
    return melhor


def _paginas_do_documento(meta: dict) -> set:
    """
    Paginas cobertas por um documento-pai.

    A partir da Etapa 1 um pai atravessa varias paginas (as paginas do arquivo
    sao concatenadas antes do fatiamento, CHK-1), entao comparar apenas
    `meta["pagina"]` passou a ser insuficiente: um pai que vai da pagina 1 a 25
    responderia so pela pagina 1, e a busca deterministica por "o que diz a
    pagina 20?" nao acharia nada. `paginas` traz a lista completa; os campos
    antigos ficam como fallback para vetores gravados antes desta mudanca.
    """
    brutas = meta.get("paginas")
    if brutas:
        numeros = set()
        for parte in str(brutas).split(","):
            parte = parte.strip()
            if parte.isdigit():
                numeros.add(int(parte))
        if numeros:
            return numeros

    try:
        return {int(meta.get("pagina", meta.get("page")))}
    except (ValueError, TypeError):
        return set()


def get_documents_by_page(page: int, filename: Optional[str] = None) -> List[Document]:
    """
    Localiza documentos pais correspondentes a uma página específica e opcionalmente
    a um arquivo específico, com garantia determinística.
    """
    results = []
    keys = list(_store.yield_keys())
    norm_filter_file = _normalize_str(filename) if filename else None
    ocultos = nomes_em_indexacao()

    for k in keys:
        d = _store.mget([k])[0]
        if not d:
            continue

        meta = d.metadata or {}
        doc_file = meta.get("nome_arquivo", "")
        if doc_file in ocultos:
            continue
        if norm_filter_file and norm_filter_file not in _normalize_str(doc_file):
            continue

        if page in _paginas_do_documento(meta):
            d.id = k
            results.append(d)

    return results


# =====================================================================
# REC-2: RELEVÂNCIA MEDIDA E ABSTENÇÃO REAL
# =====================================================================

# Palavras sem conteúdo para medir quanto da pergunta um trecho cobre. Já
# normalizadas (sem acento, minúsculas), como saem do `bm25_preprocess`.
_STOPWORDS_PERGUNTA = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "da", "do", "das", "dos", "e", "em", "no",
    "na", "nos", "nas", "ao", "aos", "para", "pra", "por", "pelo", "pela", "pelos", "pelas", "com", "sem",
    "que", "qual", "quais", "quem", "como", "onde", "quando", "quanto", "quanta", "quantos", "quantas",
    "se", "sobre", "entre", "ate", "mais", "menos", "ser", "sao", "esta", "estao", "este", "esta", "isso",
    "isto", "essa", "esse", "ou", "nao", "sim", "ja", "ha", "tem", "ter", "foi", "sera", "seu", "sua",
    "seus", "suas", "lhe", "me", "voce", "diz", "dizem", "fala", "falam", "trata", "consta", "ainda",
    "qualquer", "algum", "alguma", "todo", "toda", "todos", "todas", "muito", "pouco", "ele", "ela",
    # Verbos de pedido e palavras de conversa. Não estão no acervo, então pesariam
    # como os termos mais raros e derrubariam a cobertura de pergunta legítima:
    # medido (10/11), "explica pra mim o que tem no Edital pregão, quantas
    # paginas tem?" e "resuma o contrato" ficavam abaixo do limiar e o sistema
    # se abstinha. "Página" fica de fora porque é assunto do filtro de página.
    "explica", "explique", "explicar", "explicacao", "resuma", "resumir", "resume", "resumo",
    "mostre", "mostra", "mostrar", "diga", "dizer", "fale", "falar", "descreva", "descrever",
    "liste", "listar", "cite", "citar", "informe", "informar", "quero", "queria", "gostaria",
    "saber", "poderia", "pode", "podem", "favor", "mim", "pro", "consegue", "preciso", "ajude",
    "ajuda", "existe", "existem", "coisa", "coisas", "aqui", "pagina", "paginas", "pag", "faco",
}


@dataclass
class CandidatoAvaliado:
    """Um documento-pai que a busca considerou, com a medida de cada critério."""
    doc: Document
    chave: str
    sim_densa: Optional[float] = None       # cosseno do melhor filho com a pergunta
    bm25: float = 0.0                        # pontuação BM25 do pai
    cobertura_lexica: float = 0.0            # fração do peso (IDF) da pergunta presente no pai
    por_pagina: bool = False                 # veio do filtro determinístico de página
    rrf: float = 0.0
    relevancia: float = 0.0                  # sim_densa + peso * cobertura_lexica
    pertinente: bool = False
    motivo: str = ""

    def resumo(self) -> dict:
        meta = self.doc.metadata or {}
        ini, fim = meta.get("pagina_inicial"), meta.get("pagina_final")
        paginas = f"{ini}-{fim}" if ini is not None and fim is not None and fim != ini else meta.get("pagina", ini)
        return {
            "arquivo": meta.get("nome_arquivo", "?"),
            "paginas": paginas,
            "relevancia": round(self.relevancia, 4),
            "sim_densa": None if self.sim_densa is None else round(self.sim_densa, 4),
            "bm25": round(self.bm25, 3),
            "cobertura_lexica": round(self.cobertura_lexica, 3),
            "por_pagina": self.por_pagina,
            "pertinente": self.pertinente,
            "motivo": self.motivo,
        }


@dataclass
class Recuperacao:
    """
    Resultado da busca: os documentos pertinentes, na ordem de relevância, e
    a avaliação de TODOS os candidatos (inclusive os descartados), para o dossiê.
    `docs` vazio = nenhum documento pertinente: o sistema se abstém.
    """
    docs: List[Document]
    candidatos: List[CandidatoAvaliado] = field(default_factory=list)
    degradacoes: List[str] = field(default_factory=list)
    pagina_pedida: Optional[int] = None
    arquivo_pedido: Optional[str] = None
    # REC-9: os arquivos que a busca podia consultar (os da auditoria); None = o índice inteiro.
    escopo: Optional[List[str]] = None
    # A pergunta cita pelo nome um arquivo indexado que NÃO é da auditoria.
    arquivo_fora_do_escopo: Optional[str] = None
    # Diferencial #2: normas em vigor trazidas ao contexto no lugar da revogada
    # (`vigencia_acervo.aplicar_versao_vigente`). Vazio na maioria das consultas.
    versoes: List[dict] = field(default_factory=list)

    @property
    def abstencao(self) -> bool:
        return not self.docs

    def resumo(self) -> dict:
        resumo = self._resumo_da_busca()
        if self.versoes:
            resumo["versoes_em_vigor"] = list(self.versoes)
        return resumo

    def _resumo_da_busca(self) -> dict:
        return {
            "limiares": {
                "relevancia_min": settings.RELEVANCE_MIN_SCORE,
                "peso_lexico": settings.RELEVANCE_LEXICAL_WEIGHT,
            },
            "escopo": self.escopo,
            "pagina_pedida": self.pagina_pedida,
            "arquivo_pedido": self.arquivo_pedido,
            "arquivo_fora_do_escopo": self.arquivo_fora_do_escopo,
            "pertinentes": len(self.docs),
            "candidatos": [c.resumo() for c in self.candidatos],
            "degradacoes": list(self.degradacoes),
        }


def _termos_da_pergunta(query: str) -> List[str]:
    vistos, termos = set(), []
    for t in bm25_preprocess(query):
        if len(t) < 2 or t in _STOPWORDS_PERGUNTA or t in vistos:
            continue
        vistos.add(t)
        termos.append(t)
    return termos


def _busca_densa(query: str, ocultos: set, escopo: Optional[set] = None):
    """
    `({id do pai: (melhor cosseno entre os filhos, Document do pai)}, sim_do_pai)`.

    `sim_do_pai(id)` mede o cosseno de um pai que NÃO apareceu entre os filhos
    mais próximos (achado só pela BM25), com o mesmo vetor da pergunta: todo
    candidato precisa das duas medidas para a relevância combinada.

    Com `escopo` (REC-9) o filtro vai na própria busca do Chroma, e não depois
    dela: os `RELEVANCE_CHILD_POOL` filhos mais próximos são todos da auditoria.
    Filtrar depois deixaria a vaga para documentos de fora — o `documento.pdf`
    (42 pais) e o `Brain-Docs - Artefatos.pdf` (20) ocupam a maior parte do índice.
    """
    vs = get_vector_store()
    vetor = vs.embeddings.embed_query(query)
    filtro = {"nome_arquivo": {"$in": sorted(escopo)}} if escopo is not None else None
    filhos = vs.similarity_search_by_vector_with_relevance_scores(vetor, k=settings.RELEVANCE_CHILD_POOL, filter=filtro)
    melhor: dict = {}
    for filho, distancia in filhos:
        pid = (filho.metadata or {}).get("doc_id")
        if not pid:
            continue
        # Coleção em cosseno (REC-1): o Chroma devolve a DISTÂNCIA, 1 - cosseno.
        sim = 1.0 - float(distancia)
        if pid not in melhor or sim > melhor[pid]:
            melhor[pid] = sim

    def sim_do_pai(pid: str) -> Optional[float]:
        achados = vs.similarity_search_by_vector_with_relevance_scores(vetor, k=1, filter={"doc_id": pid})
        return 1.0 - float(achados[0][1]) if achados else None

    if not melhor:
        return {}, sim_do_pai
    pais = _store.mget(list(melhor))
    saida = {}
    for pid, pai in zip(melhor, pais):
        if pai is None or not _visivel((pai.metadata or {}).get("nome_arquivo"), ocultos, escopo):
            continue
        pai.id = pid
        saida[pid] = (melhor[pid], pai)
    return saida, sim_do_pai


def _visivel(nome: Optional[str], ocultos: set, escopo: Optional[set]) -> bool:
    """O arquivo pode entrar na resposta: não está sendo indexado e é da auditoria (REC-9)."""
    return nome not in ocultos and (escopo is None or nome in escopo)


def _busca_lexica(query: str, k: int, ocultos: set, escopo: Optional[set] = None) -> dict:
    """
    {id do pai: (bm25, cobertura léxica, Document)} para todo pai com pontuação > 0.

    Com `escopo` (REC-9) só entram pais da auditoria, mas o IDF continua o do
    índice inteiro: é com ele que o limiar de relevância foi calibrado (10/11).
    """
    bm25 = get_bm25_retriever(k=k)
    if bm25 is None:
        return {}
    termos = _termos_da_pergunta(query)
    if not termos:
        return {}
    vec = bm25.vectorizer
    escores = vec.get_scores(bm25_preprocess(query))
    # Termo que não existe no acervo pesa como o mais raro possível: pergunta
    # cujas palavras o acervo nunca viu não está coberta por ele.
    idf_ausente = math.log(vec.corpus_size + 0.5) - math.log(0.5)
    pesos = {t: vec.idf.get(t, idf_ausente) for t in termos}
    total = sum(max(p, 0.0) for p in pesos.values()) or 1.0

    saida = {}
    for i, doc in enumerate(bm25.docs):
        if escores[i] <= 0 or not _visivel((doc.metadata or {}).get("nome_arquivo"), ocultos, escopo):
            continue
        freqs = vec.doc_freqs[i]
        cobertura = sum(max(p, 0.0) for t, p in pesos.items() if t in freqs) / total
        saida[doc.id] = (float(escores[i]), cobertura, doc)
    return saida


def recuperar_documentos(
    query: str,
    k: int = 10,
    filter_query: Optional[str] = None,
    escopo: Optional[Collection[str]] = None,
) -> Recuperacao:
    """
    Busca híbrida (densa + BM25) com relevância MEDIDA por documento (REC-2).

    A versão anterior (EnsembleRetriever) devolvia sempre os k primeiros por
    posição, sem pontuação absoluta: uma pergunta sobre algo que o acervo não
    tem recebia 10 trechos do mesmo jeito, e abster-se dependia de o modelo
    perceber sozinho que nada servia. Aqui cada pai recebe uma relevância

        relevancia = sim_densa + RELEVANCE_LEXICAL_WEIGHT * cobertura_lexica

    - `sim_densa`: cosseno do filho mais próximo da pergunta;
    - `cobertura_lexica`: fração do peso (IDF) das palavras de conteúdo da
      pergunta presente no pai — o que pega número de norma, sigla e código,
      que a busca densa enxerga mal;

    e só entra no contexto com relevancia >= RELEVANCE_MIN_SCORE. Combinar é
    medido, não gosto: sozinho, o cosseno do nomic não separa (pergunta sobre a
    capital da Austrália chegou a 0,753 contra o acervo; pai com o fato
    perguntado, a 0,713), e as duas medidas juntas separam com folga — ver
    `tools/calibrar_relevancia.py` e PROJECT_CONTEXT §3 (Etapa 3).

    A página pedida explicitamente na pergunta (filtro determinístico) entra
    sempre. A ordem é a fusão por posição das duas buscas (RRF, como fazia o
    EnsembleRetriever, pesos iguais). Falha de uma das buscas não é engolida em
    silêncio (a lição do `rank_bm25` ausente, §6 de 11/09): vira `degradacoes`,
    que vai para o dossiê.

    `query` alimenta a busca; `filter_query` (a pergunta ORIGINAL do usuário,
    BUG-COND-1) alimenta os filtros determinísticos de página e arquivo.

    `escopo` (REC-9): os arquivos da auditoria. Só eles entram — na busca densa,
    na BM25, no filtro de página e na menção a arquivo. None = o índice inteiro
    (consultas anteriores ao REC-9 e ferramentas de medição). Antes, toda
    auditoria consultava o índice de TODAS: o `Brain-Docs - Artefatos.pdf`,
    importado por uma auditoria que nem existe mais, entrava no contexto de
    perguntas de outra que listava só o contrato, o edital e a resolução.
    """
    filter_ref = filter_query if filter_query is not None else query
    escopo_set = None if escopo is None else set(escopo)
    page_num = detect_page_number(filter_ref)
    filename = detect_filename_mention(filter_ref, escopo_set)
    # A pergunta pode citar pelo nome um arquivo indexado que não é da auditoria.
    # Aí a página pedida é DELE: tomar a página N dos documentos da auditoria
    # responderia sobre outro arquivo como se fosse o pedido.
    fora_do_escopo = None
    if escopo_set is not None and filename is None:
        citado = detect_filename_mention(filter_ref)
        fora_do_escopo = citado if citado and citado not in escopo_set else None
    ocultos = nomes_em_indexacao()
    degradacoes: List[str] = []

    if escopo_set is not None and not (escopo_set - ocultos):
        # Auditoria sem documento disponível: nada a consultar.
        return Recuperacao(docs=[], escopo=sorted(escopo_set), pagina_pedida=page_num,
                           arquivo_fora_do_escopo=fora_do_escopo)

    page_docs: List[Document] = []
    if page_num is not None and not fora_do_escopo:
        print(f"[vector_ops] Página identificada na consulta: {page_num} (Filtro de arquivo: {filename or 'Todos'})")
        page_docs = [d for d in get_documents_by_page(page_num, filename)
                     if _visivel((d.metadata or {}).get("nome_arquivo"), ocultos, escopo_set)]
        print(f"[vector_ops] Documentos determinísticos encontrados para a página {page_num}: {len(page_docs)}")
    elif fora_do_escopo:
        print(f"[vector_ops] A pergunta cita '{fora_do_escopo}', que não é desta auditoria; filtro de página ignorado.")

    densos: dict = {}
    sim_do_pai = None
    try:
        densos, sim_do_pai = _busca_densa(query, ocultos, escopo_set)
    except Exception as e:
        degradacoes.append(f"busca densa indisponível ({type(e).__name__}: {e})")
    lexicos: dict = {}
    try:
        lexicos = _busca_lexica(query, k, ocultos, escopo_set)
    except Exception as e:
        degradacoes.append(f"busca lexical (BM25) indisponível ({type(e).__name__}: {e})")

    candidatos: dict = {}

    def candidato(chave: str, doc: Document) -> CandidatoAvaliado:
        if chave not in candidatos:
            candidatos[chave] = CandidatoAvaliado(doc=doc, chave=chave)
        return candidatos[chave]

    for doc in page_docs:
        candidato(str(doc.id), doc).por_pagina = True

    ordem_densa = sorted(densos, key=lambda c: densos[c][0], reverse=True)
    for pos, chave in enumerate(ordem_densa):
        c = candidato(chave, densos[chave][1])
        c.sim_densa = densos[chave][0]
        c.rrf += 0.5 / (60 + pos + 1)

    ordem_lexica = sorted(lexicos, key=lambda c: lexicos[c][0], reverse=True)[:max(k, 1) * 2]
    for pos, chave in enumerate(ordem_lexica):
        candidato(chave, lexicos[chave][2]).rrf += 0.5 / (60 + pos + 1)

    falha_sim = False
    for c in candidatos.values():
        if c.chave in lexicos:
            c.bm25, c.cobertura_lexica = lexicos[c.chave][0], lexicos[c.chave][1]
        if c.sim_densa is None and sim_do_pai is not None and not falha_sim:
            try:
                c.sim_densa = sim_do_pai(c.chave)
            except Exception as e:
                falha_sim = True
                degradacoes.append(f"similaridade de pais achados só pela BM25 indisponível ({type(e).__name__}: {e})")
        c.relevancia = (c.sim_densa or 0.0) + settings.RELEVANCE_LEXICAL_WEIGHT * c.cobertura_lexica
        if c.por_pagina:
            c.pertinente, c.motivo = True, "página pedida na pergunta"
        elif c.relevancia >= settings.RELEVANCE_MIN_SCORE:
            c.pertinente, c.motivo = True, "acima do limiar"
        else:
            c.motivo = "abaixo do limiar"

    for d in degradacoes:
        print(f"[vector_ops] DEGRADAÇÃO: {d}")

    ordenados = sorted(candidatos.values(), key=lambda c: (not c.por_pagina, -c.rrf))
    pertinentes = [c for c in ordenados if c.pertinente][:k]

    return Recuperacao(
        docs=[c.doc for c in pertinentes],
        candidatos=ordenados,
        degradacoes=degradacoes,
        pagina_pedida=page_num,
        arquivo_pedido=filename,
        escopo=None if escopo_set is None else sorted(escopo_set),
        arquivo_fora_do_escopo=fora_do_escopo,
    )


def retrieve_relevant_documents(
    query: str, k: int = 10, filter_query: Optional[str] = None, escopo: Optional[Collection[str]] = None,
) -> List[Document]:
    """Só os documentos pertinentes de `recuperar_documentos` (mantido para quem precisa só da lista)."""
    return recuperar_documentos(query, k=k, filter_query=filter_query, escopo=escopo).docs
