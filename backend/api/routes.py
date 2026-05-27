import time
import os
from fastapi import APIRouter, HTTPException, UploadFile, File

from api.models import ChatRequest, ChatResponse
from backend.parsers.models.base_parser import BaseAgent
from parsers.pdf_parser import PDFAgent
from parsers.txt_parser import TXTAgent

from data_processing.vector_ops import get_parent_document_retriever
from data_processing.pandas_calc import save_structured_file, get_pandas_audit_agent
from ai_engine.llm_client import get_llm
from core.config import settings

from langchain_core.tools import Tool
from langchain_core.prompts import PromptTemplate

router = APIRouter(prefix="/api", tags=["API"])

@router.post("/ingest")
def ingest_document(files: list[UploadFile] = File(...)):
    if not files or len(files) == 0:
        raise HTTPException(status_code=404, detail="ERRO: Nenhum arquivo encontrado.")

    results = []
    
    for file in files:
        ext = file.filename.split(".")[-1].lower()
        
        # Ingestão de dados estruturados para Pandas (CSV/JSON)
        if ext in ["csv", "json"]:
            file_bytes = file.file.read()
            save_structured_file(file_bytes, file.filename)
            results.append({
                "filename": file.filename,
                "status": "success", 
                "message": f"Arquivo estruturado {ext.upper()} armazenado com sucesso.", 
                "pages_processed": 1
            })
            continue

        # Redirecionamento correto de arquivos textuais e PDFs para seus Parsers
        AGENT_REGISTRY = {
            "pdf": PDFAgent,
            "txt": TXTAgent
        }
        
        agent_class = AGENT_REGISTRY.get(ext)

        if not agent_class:
            results.append({
                "filename": file.filename,
                "status": "error", 
                "message": "Extensão de arquivo inválida para processamento.", 
                "pages_processed": 0
            })
            continue

        agent = agent_class(file)
        try:
            res = agent.process()
            res["filename"] = file.filename
            results.append(res)
        except Exception as e:
            results.append({
                "filename": file.filename,
                "status": "error",
                "message": f"Falha ao processar arquivo: {str(e)}",
                "pages_processed": 0
            })
            
    return {"status": "success", "message": f"{len(files)} arquivos processados.", "results": results}

@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    llm = get_llm(temperature=0.0)
    question = request.question

    # --- Heurística de roteamento ---
    # Palavras que sugerem consulta a dados tabulares (CSV/JSON via Pandas)
    TABELA_KEYWORDS = [
        "total", "soma", "media", "calcula", "quanto", "quantos",
        "planilha", "coluna", "linha", "csv", "valor", "salario",
        "numero", "numeros", "numericos", "dados", "tabela", "diferenca"
    ]
    question_lower = question.lower()
    pandas_agent = get_pandas_audit_agent()
    use_pandas = pandas_agent and any(kw in question_lower for kw in TABELA_KEYWORDS)

    context = ""

    # --- Execução da ferramenta escolhida ---
    if use_pandas:
        try:
            result = pandas_agent.invoke({"input": question})
            raw = result.get("output", "")
            # Se o agente Pandas retornou algo útil, devolve direto
            if raw and "stopped" not in raw.lower() and len(raw.strip()) > 5:
                return ChatResponse(answer=raw)
        except Exception as e:
            print(f"[chat] Pandas falhou, fallback para RAG: {e}")

    # --- Fallback: busca semântica (ChromaDB/RAG) ---
    try:
        retriever = get_parent_document_retriever()
        docs = retriever.invoke(question)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Falha ao acessar ChromaDB: {e}")

    if not docs:
        return ChatResponse(answer="Nao encontrei informacoes relevantes nos documentos disponíveis.")

    # Decodifica o conteudo dos chunks (garante texto limpo mesmo se vier como bytes)
    chunks = []
    for doc in docs:
        content = doc.page_content
        if isinstance(content, bytes):
            content = content.decode("utf-8", errors="replace")
        elif isinstance(content, str) and (content.startswith("b'") or content.startswith('b"')):
            try:
                content = eval(content).decode("utf-8", errors="replace")
            except Exception:
                pass
        chunks.append(content)

    context = "\n\n---\n\n".join(chunks)

    # --- Síntese da resposta via LLM ---
    synthesis_prompt = f"""Voce e um assistente de auditoria. Com base nos trechos de documentos abaixo, \
responda a pergunta em Portugues do Brasil de forma clara e objetiva. \
Se a resposta estiver nos documentos, cite-a diretamente. \
Se nao estiver, diga que nao encontrou a informacao.

Documentos:
{context}

Pergunta: {question}

Resposta:"""

    try:
        response = llm.invoke(synthesis_prompt)
        answer = response.content if hasattr(response, "content") else str(response)
        return ChatResponse(answer=answer.strip())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Falha na sintese da resposta: {e}")

