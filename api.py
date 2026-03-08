import os
import time
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from core.config import settings
from ingestion.pdf_loader import load_pdf
from processing.chunker import inject_audit_metadata
from database.vector_store import get_parent_document_retriever, get_vector_store
from llm.gemini_client import get_gemini_llm
from llm.prompts import get_rag_prompt

from langchain_classic.chains.combine_documents.stuff import create_stuff_documents_chain
from langchain_classic.chains.retrieval import create_retrieval_chain
from langchain_core.prompts import PromptTemplate

# Inicializaçao do FastAPI
app = FastAPI(title="Brain-Docs API", description="API para Sistema de Auditoria RAG", version="1.0.0")

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Permite o frontend (ex: localhost:5173) acessar a API
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    question: str

@app.post("/api/ingest")
def ingest_document():
    if not settings.GOOGLE_API_KEY or settings.GOOGLE_API_KEY == "sua_chave_de_api_aqui":
        raise HTTPException(status_code=500, detail="ERRO: GOOGLE_API_KEY não configurada no '.env'.")

    target_file = "documento.pdf"
    try:
        docs = load_pdf(target_file)
        
        # ATENÇÃO: Contorno de limites da API Gratuita (Google Generative AI Quotas)
        if len(docs) > 3:
            docs = docs[:3]
            
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=f"ERRO: Arquivo 'documento.pdf' não encontrado na raiz/data. {e}")

    # Processamento e Metadados
    docs = [d for d in docs if d.page_content.strip()]
    docs_with_metadata = inject_audit_metadata(docs)

    # Indexação e PDR
    retriever = get_parent_document_retriever()
    collection_count = len(retriever.vectorstore.get()["ids"]) if hasattr(retriever.vectorstore, "get") else 0
    
    if collection_count == 0:
        batch_size = 2
        total_batches = (len(docs_with_metadata) + batch_size - 1) // batch_size
        
        for i in range(0, len(docs_with_metadata), batch_size):
            batch = docs_with_metadata[i:i + batch_size]
            current_batch_num = (i // batch_size) + 1
            retriever.add_documents(batch)
            if current_batch_num < total_batches:
                time.sleep(30)
    else:
        # Base já preenchida. Recriando do zero para garantir as amarras in-memory do PDR.
        retriever.vectorstore.delete_collection()
        retriever.vectorstore = get_vector_store()
        
        batch_size = 1
        total_batches = (len(docs_with_metadata) + batch_size - 1) // batch_size
        
        for i in range(0, len(docs_with_metadata), batch_size):
            batch = docs_with_metadata[i:i + batch_size]
            current_batch_num = (i // batch_size) + 1
            try:
                retriever.add_documents(batch)
            except Exception as e:
                time.sleep(60)
                retriever.add_documents(batch)

            if current_batch_num < total_batches:
                time.sleep(45)

    return {"status": "success", "message": "Documento indexado com sucesso", "pages_processed": len(docs)}

@app.post("/api/chat")
def chat(request: ChatRequest):
    if not settings.GOOGLE_API_KEY or settings.GOOGLE_API_KEY == "sua_chave_de_api_aqui":
        raise HTTPException(status_code=500, detail="ERRO: GOOGLE_API_KEY não configurada no '.env'.")

    retriever = get_parent_document_retriever()
    llm = get_gemini_llm(temperature=0.0)
    prompt = get_rag_prompt()
    
    document_prompt = PromptTemplate.from_template(
        "Jurisdição: {jurisdicao} | Ano Fiscal: {ano_fiscal} | Tipo: {tipo_documento}\nCONTEÚDO: {page_content}"
    )
    
    combine_docs_chain = create_stuff_documents_chain(llm, prompt, document_prompt=document_prompt)
    retrieval_chain = create_retrieval_chain(retriever, combine_docs_chain)
    
    relevant_docs = retriever.invoke(request.question)
    
    if not relevant_docs:
        return {"answer": "O Retriever de Documentos Pais não encontrou informações na base suficientemente relevantes para essa pergunta."}
    
    try:
        response = retrieval_chain.invoke({"input": request.question})
        return {"answer": response.get("answer", "").strip()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Falha na inferência LLM: {e}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
