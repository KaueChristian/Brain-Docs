import time
from fastapi import APIRouter, HTTPException

from api.models import ChatRequest, ChatResponse
from data_processing.pdf_loader import load_pdf
from data_processing.chunker import inject_audit_metadata
from data_processing.vector_ops import get_parent_document_retriever, get_vector_store
from ai_engine.llm_client import get_llm
from ai_engine.prompts import get_rag_prompt
from core.config import settings
import os

from langchain_classic.chains.combine_documents import create_stuff_documents_chain
from langchain_classic.chains.retrieval import create_retrieval_chain
from langchain_core.prompts import PromptTemplate

router = APIRouter(prefix="/api", tags=["API"])

@router.post("/ingest")
def ingest_document():
    pdf_files = [f for f in os.listdir(settings.DATA_DIR) if f.lower().endswith('.pdf')]
    
    if not pdf_files:
        raise HTTPException(status_code=404, detail="ERRO: Nenhum arquivo PDF encontrado na pasta de dados.")

    all_docs = []
    
    for target_file in pdf_files:
        try:
            docs = load_pdf(target_file)
            
            # Limitando páginas por arquivo 
            if len(docs) > 100:
                docs = docs[:100]
                
            all_docs.extend(docs)
        except Exception as e:
            print(f"Erro ao carregar {target_file}: {e}")

    # Processamento e Metadados
    docs = [d for d in all_docs if hasattr(d, "page_content") and d.page_content and d.page_content.strip()]
    docs_with_metadata = inject_audit_metadata(docs)

    # Indexação e PDR
    retriever = get_parent_document_retriever()
    
    # Validação do repositório para reset
    try:
        collection_count = len(retriever.vectorstore.get()["ids"]) if hasattr(retriever.vectorstore, "get") else 0
        if collection_count > 0:
            retriever.vectorstore.delete_collection()
            retriever.vectorstore = get_vector_store()
            
            # Limpar blocos órfãos de indexações anteriores
            if os.path.exists(settings.PARENT_STORE_DIR):
                for file_name in os.listdir(settings.PARENT_STORE_DIR):
                    if file_name.endswith(".json"):
                        os.remove(os.path.join(settings.PARENT_STORE_DIR, file_name))
    except Exception:
        pass
        
    batch_size = 2
    total_batches = (len(docs_with_metadata) + batch_size - 1) // batch_size
    
    for i in range(0, len(docs_with_metadata), batch_size):
        batch = docs_with_metadata[i:i + batch_size]
        current_batch_num = (i // batch_size) + 1
        
        retriever.add_documents(batch)
        
        if current_batch_num < total_batches:
            time.sleep(1)

    return {"status": "success", "message": f"{len(pdf_files)} documento(s) indexado(s) com sucesso", "pages_processed": len(docs_with_metadata)}

@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    retriever = get_parent_document_retriever()
    llm = get_llm(temperature=0.0)
    prompt = get_rag_prompt()
    
    document_prompt = PromptTemplate.from_template(
        "Arquivo: {nome_arquivo} | Página: {pagina} | Jurisdição: {jurisdicao} | Ano Fiscal: {ano_fiscal} | Tipo: {tipo_documento}\nCONTEÚDO: {page_content}"
    )
    
    combine_docs_chain = create_stuff_documents_chain(llm, prompt, document_prompt=document_prompt)
    retrieval_chain = create_retrieval_chain(retriever, combine_docs_chain)
    
    try:
        relevant_docs = retriever.invoke(request.question)
        if not relevant_docs:
            return ChatResponse(answer="O Retriever de Documentos Pais não encontrou informações na base suficientemente relevantes para essa pergunta.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Falha ao realizar busca no ChromaDB. Certifique-se de que os embeddings estão operacionais no Ollama. {e}")
        
    try:
        response = retrieval_chain.invoke({"input": request.question})
        return ChatResponse(answer=response.get("answer", "").strip())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Falha na inferência LLM comunicando com o Ollama: {e}")
