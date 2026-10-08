import os
import json
import re
import unicodedata
from typing import Optional, List

from langchain_classic.retrievers import ParentDocumentRetriever, EnsembleRetriever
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
    """
    global _bm25_retriever
    if _bm25_retriever is not None:
        _bm25_retriever.k = k
        return _bm25_retriever

    keys = list(_store.yield_keys())
    if not keys:
        return None

    docs = [d for d in _store.mget(keys) if d and hasattr(d, "page_content") and d.page_content]
    if not docs:
        return None

    _bm25_retriever = BM25Retriever.from_documents(docs, k=k, preprocess_func=bm25_preprocess)
    return _bm25_retriever


def get_hybrid_retriever(k_dense: int = 10, k_bm25: int = 5, weights: Optional[List[float]] = None) -> EnsembleRetriever:
    """
    Cria um EnsembleRetriever combinando:
    - ParentDocumentRetriever (busca vetorial densa com ChromaDB)
    - BM25Retriever (busca lexical esparsa por palavras exatas/siglas/códigos)
    """
    dense_retriever = get_parent_document_retriever()
    dense_retriever.search_kwargs["k"] = k_dense

    bm25_retriever = get_bm25_retriever(k=k_bm25)
    if bm25_retriever is None:
        return dense_retriever

    ensemble_weights = weights if weights is not None else [0.5, 0.5]
    return EnsembleRetriever(
        retrievers=[dense_retriever, bm25_retriever],
        weights=ensemble_weights
    )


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


def detect_filename_mention(query: str) -> Optional[str]:
    """Identifica se o usuário mencionou o nome ou fragmento de um arquivo indexado."""
    norm_query = _normalize_str(query)
    keys = list(_store.yield_keys())
    all_filenames = set()

    ocultos = nomes_em_indexacao()
    for k in keys:
        d = _store.mget([k])[0]
        if d and d.metadata and "nome_arquivo" in d.metadata:
            if d.metadata["nome_arquivo"] not in ocultos:
                all_filenames.add(d.metadata["nome_arquivo"])

    for fname in all_filenames:
        norm_fname = _normalize_str(fname)
        base_no_ext = os.path.splitext(fname)[0]
        norm_base = _normalize_str(base_no_ext)

        # Correspondência exata do nome ou do nome sem extensão
        if norm_fname in norm_query or norm_base in norm_query:
            return fname

        # Correspondência de termos-chave do nome (ex: "governanca", "termo")
        for word in norm_base.split():
            if len(word) >= 5 and word in norm_query:
                return fname

    return None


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
            results.append(d)

    return results


def retrieve_relevant_documents(query: str, k: int = 10, filter_query: Optional[str] = None) -> List[Document]:
    """
    Recupera documentos com máxima precisão combinando:
    1. Filtro determinístico por página (se a pergunta citar página específica e/ou arquivo).
    2. Busca Híbrida (BM25 para termos exatos/códigos/siglas + Vetorial/ChromaDB para significado semântico).
    3. Deduplicação inteligente preservando os documentos da página solicitada no topo do contexto.

    `query` é usada na busca (semântica + lexical). `filter_query`, quando
    informada, é a que alimenta os filtros determinísticos de página e arquivo.

    Essa separação existe por um bug comprovado em teste real: a pergunta passa
    antes por uma reescrita feita pela própria LLM (`get_condensed_question`),
    que introduz palavras que o usuário nunca escreveu. Na pergunta "o que diz a
    pagina 45?" (sem citar arquivo algum), a reescrita virou "O que a página 45
    *do documento* relata..." — e o "documento" introduzido casou com
    `documento.pdf`, travando o filtro nesse arquivo e fazendo a página 45 do
    `GOVERNANÇA.pdf` desaparecer silenciosamente do contexto. Filtro determinístico
    precisa obedecer ao que o usuário escreveu, não ao que a LLM parafraseou.
    """
    filter_ref = filter_query if filter_query is not None else query
    page_num = detect_page_number(filter_ref)
    filename = detect_filename_mention(filter_ref)

    page_docs = []
    if page_num is not None:
        print(f"[vector_ops] Página identificada na consulta: {page_num} (Filtro de arquivo: {filename or 'Todos'})")
        page_docs = get_documents_by_page(page_num, filename)
        print(f"[vector_ops] Documentos determinísticos encontrados para a página {page_num}: {len(page_docs)}")

    try:
        hybrid_retriever = get_hybrid_retriever(k_dense=k, k_bm25=k)
        hybrid_docs = hybrid_retriever.invoke(query)
    except Exception as e:
        print(f"[vector_ops] Falha no EnsembleRetriever ({e}), caindo de volta para o ParentDocumentRetriever...")
        dense_retriever = get_parent_document_retriever()
        dense_retriever.search_kwargs["k"] = k
        hybrid_docs = dense_retriever.invoke(query)

    # Arquivo ainda em indexacao (ou em remocao) nao entra na resposta: seus
    # lotes aparecem no indice um a um, e um documento conhecido so em parte
    # leva o modelo a afirmar com seguranca coisas sobre o que ele nao leu.
    ocultos = nomes_em_indexacao()
    if ocultos:
        hybrid_docs = [d for d in hybrid_docs if (d.metadata or {}).get("nome_arquivo") not in ocultos]
        page_docs = [d for d in page_docs if (d.metadata or {}).get("nome_arquivo") not in ocultos]

    ordered_docs = []
    seen_contents = set()

    for doc in page_docs:
        key = (
            doc.metadata.get("nome_arquivo", ""),
            doc.metadata.get("pagina", ""),
            doc.page_content.strip()[:150]
        )
        if key not in seen_contents:
            seen_contents.add(key)
            ordered_docs.append(doc)

    for doc in hybrid_docs:
        key = (
            doc.metadata.get("nome_arquivo", ""),
            doc.metadata.get("pagina", ""),
            doc.page_content.strip()[:150]
        )
        if key not in seen_contents:
            seen_contents.add(key)
            ordered_docs.append(doc)

    return ordered_docs[:k]


