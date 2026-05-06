import time
from fastapi import APIRouter, HTTPException, UploadFile, File

from api.models import ChatRequest, ChatResponse
from agents.models.base_agent import BaseAgent
from agents.pdf_agent import PDFAgent
from agents.txt_agent import TXTAgent
from agents.json_agent import JSONAgent
from data_processing.file_loaders import load_json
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
def ingest_document(file: UploadFile = File(...)):
    if not file:
        raise HTTPException(status_code=404, detail="ERRO: Nenhum arquivo PDF encontrado na pasta de dados.")

    AGENT_REGISTRY = {
        "pdf": PDFAgent,
        "txt": TXTAgent,
        "json": JSONAgent
    }
    
    agent = AGENT_REGISTRY.get(file.filename.split(".")[-1])(file)

    if not agent:
        return {"status": "error", "message": "extensão de arquivo invalida para processamento", "pages_processed": 0}    

    return agent.process()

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
