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

def delete_file_from_retriever(retriever, filename: str):
    """
    Remove todos os registros (documentos filhos e pais) correspondentes 
    ao nome do arquivo informado para evitar duplicidade na indexação.
    """
    vectorstore = retriever.vectorstore
    try:
        # Busca fatias filhas filtrando por nome_arquivo nos metadados
        results = vectorstore.get(where={"nome_arquivo": filename})
        ids = results.get("ids", [])
        metadatas = results.get("metadatas", [])
        
        if ids:
            print(f"[vector_ops] Removendo {len(ids)} fatias anteriores do arquivo '{filename}'...")
            
            # Coleta os IDs únicos dos documentos pais correspondentes
            parent_ids = list(set([m.get("doc_id") for m in metadatas if m and "doc_id" in m]))
            
            # Remove fatias filhas do ChromaDB
            vectorstore.delete(ids=ids)
            
            # Remove documentos pais do persistent docstore
            if parent_ids:
                print(f"[vector_ops] Removendo {len(parent_ids)} documentos pais do store...")
                retriever.docstore.mdelete(parent_ids)

            # Invalida o cache BM25 para refletir a remoção
            invalidate_bm25_cache()

        # ING-9: as coordenadas seguem os vetores. Deixar as caixas da versao
        # anterior no disco faria o destaque visual apontar para o lugar errado
        # depois de reindexar uma versao diferente do mesmo arquivo.
        remover_coordenadas(filename)
    except Exception as e:
        print(f"[vector_ops] Erro ao tentar remover registros do arquivo '{filename}': {e}")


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

    for k in keys:
        d = _store.mget([k])[0]
        if d and d.metadata and "nome_arquivo" in d.metadata:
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

    for k in keys:
        d = _store.mget([k])[0]
        if not d:
            continue

        meta = d.metadata or {}
        doc_file = meta.get("nome_arquivo", "")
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


