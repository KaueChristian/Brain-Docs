import time
import os
from fastapi import APIRouter, HTTPException, UploadFile, File

from api.models import ChatRequest, ChatResponse, ChatMessage, SourceItem
from parsers.pdf_parser import PDFAgent
from parsers.txt_parser import TXTAgent

from data_processing.vector_ops import get_parent_document_retriever
from data_processing.pandas_calc import save_structured_file, get_pandas_audit_agent, run_tabular_query
from ai_engine.llm_client import get_llm
from core.config import settings

from langchain_core.tools import Tool
from langchain_core.prompts import PromptTemplate
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
import json
import re
import ast
from pydantic import BaseModel, Field
from typing import Literal, List, Optional, Union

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

class RouteDecision(BaseModel):
    destination: Literal["TABULAR", "SEMANTIC", "HYBRID"]
    reasoning: str = Field(description="Explicacao sucinta da decisao de roteamento.")

def parse_route_decision(raw_output: str) -> RouteDecision:
    match = re.search(r"\{.*\}", raw_output, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            dest = data.get("destination", "SEMANTIC").upper()
            if dest not in ["TABULAR", "SEMANTIC", "HYBRID"]:
                dest = "SEMANTIC"
            return RouteDecision(destination=dest, reasoning=data.get("reasoning", ""))
        except Exception:
            pass
    cleaned = raw_output.upper()
    if "TABULAR" in cleaned:
        return RouteDecision(destination="TABULAR", reasoning="Fallback por correspondencia de palavra-chave.")
    elif "HYBRID" in cleaned or "HIBRID" in cleaned:
        return RouteDecision(destination="HYBRID", reasoning="Fallback por correspondencia de palavra-chave.")
    return RouteDecision(destination="SEMANTIC", reasoning="Fallback por correspondencia padrao.")

def get_condensed_question(question: str, history: List[ChatMessage], llm) -> str:
    if not history:
        return question
    
    chat_history_str = "\n".join([f"{msg.role}: {msg.content}" for msg in history])
    condense_prompt = f"""Dado o seguinte historico de conversa e uma pergunta de acompanhamento, reformule a pergunta de acompanhamento para ser uma pergunta independente (standalone), em Portugues do Brasil, contendo todo o contexto necessario para busca em documentos. Nao responda a pergunta, apenas reformule-a se necessario, ou retorne-a exatamente igual se ela ja for independente.

Historico de Conversa:
{chat_history_str}

Pergunta de Acompanhamento: {question}
Pergunta independente:"""

    try:
        condense_res = llm.invoke(condense_prompt)
        condense_text = condense_res.content if hasattr(condense_res, "content") else str(condense_res)
        return condense_text.strip()
    except Exception as e:
        print(f"Erro ao condensar pergunta: {e}")
        return question

@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    llm = get_llm(temperature=0.0)
    question = request.question
    history = request.history or []

    # 1. Roteamento de Intencoes usando a LLM
    chat_history_str = "\n".join([f"{msg.role}: {msg.content}" for msg in history])
    
    routing_prompt = f"""Voce e o roteador de intencoes inteligente do sistema de auditoria 'Brain-Docs'.
Seu trabalho e analisar a pergunta do usuario e o historico de conversa para decidir qual ferramenta deve ser acionada.
Opcoes de destino:
- "TABULAR": Se a pergunta exigir calculos contabeis, filtros, somas, medias ou qualquer operacao com dados numericos contidos em planilhas (como CSV ou tabelas).
- "SEMANTIC": Se a pergunta exigir interpretacao textual, busca de clausulas, termos de editais, leis ou leitura de PDFs/documentos normativos.
- "HYBRID": Se a resposta exigir o cruzamento de ambas as ferramentas (ex: "O valor da nota fiscal X no PDF bate com a soma da planilha?").

Historico de Conversa:
{chat_history_str if chat_history_str else "Nenhum historico disponivel."}

Pergunta do Usuario: {question}

Voce deve responder APENAS com um objeto JSON valido, contendo obrigatoriamente as chaves "destination" e "reasoning":
{{
  "destination": "TABULAR" | "SEMANTIC" | "HYBRID",
  "reasoning": "Sua justificativa aqui"
}}
Nao retorne nada alem do JSON estruturado.
"""

    destination = "SEMANTIC"
    reasoning = ""
    try:
        try:
            structured_llm = llm.with_structured_output(RouteDecision)
            decision = structured_llm.invoke(routing_prompt)
            destination = decision.destination
            reasoning = decision.reasoning
        except Exception:
            response = llm.invoke(routing_prompt)
            raw_text = response.content if hasattr(response, "content") else str(response)
            decision = parse_route_decision(raw_text)
            destination = decision.destination
            reasoning = decision.reasoning
    except Exception as e:
        print(f"[chat] Falha no roteamento por LLM, usando fallback SEMANTIC: {e}")
        destination = "SEMANTIC"
        reasoning = f"Erro no roteamento: {str(e)}"

    print(f"[Roteador] Destino selecionado: {destination} | Motivo: {reasoning}")

    sources: List[SourceItem] = []
    logs: List[str] = []
    answer = ""

    # 2. Execucao dos Fluxos
    if destination == "TABULAR":
        pandas_res = run_tabular_query(question, history)
        answer = pandas_res["answer"]
        logs = pandas_res["logs"]
        return ChatResponse(answer=answer, sources=[], logs=logs)

    elif destination == "SEMANTIC":
        search_query = get_condensed_question(question, history, llm)
        print(f"[Semantic] Query de busca gerada: '{search_query}'")

        try:
            retriever = get_parent_document_retriever()
            docs = retriever.invoke(search_query)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Falha ao acessar ChromaDB: {e}")

        if not docs:
            return ChatResponse(
                answer="Nao encontrei informacoes relevantes nos documentos disponiveis.",
                sources=[],
                logs=[]
            )

        for doc in docs:
            content = doc.page_content
            if isinstance(content, bytes):
                content = content.decode("utf-8", errors="replace")
            elif isinstance(content, str) and (content.startswith("b'") or content.startswith('b"')):
                try:
                    content = ast.literal_eval(content).decode("utf-8", errors="replace")
                except Exception:
                    pass

            filename = doc.metadata.get("nome_arquivo", doc.metadata.get("source", "Desconhecido"))
            if filename != "Desconhecido":
                filename = os.path.basename(filename)

            page = doc.metadata.get("pagina", doc.metadata.get("page", None))
            if isinstance(page, str) and page.isdigit():
                page = int(page)

            sources.append(SourceItem(content=content, filename=filename, page=page))

        context_parts = []
        for src in sources:
            meta_header = f"[Arquivo: {src.filename}"
            if src.page is not None:
                meta_header += f", Página: {src.page}"
            meta_header += "]"
            context_parts.append(f"{meta_header}\n{src.content}")
        context_str = "\n\n---\n\n".join(context_parts)
        
        system_content = f"""Voce e um assistente de auditoria inteligente da central do sistema 'Brain-Docs'.
Sua responsabilidade e responder a pergunta do usuario utilizando as informacoes do contexto extraido de arquivos privados fornecido abaixo.

Se a resposta estiver nos documentos, cite-a diretamente.
Se nao estiver, diga que nao encontrou a informacao.
Sempre responda em Portugues do Brasil de forma clara e objetiva.

Documentos/Contexto:
{context_str}"""

        messages = [SystemMessage(content=system_content)]
        for msg in history:
            if msg.role == "user":
                messages.append(HumanMessage(content=msg.content))
            elif msg.role == "assistant":
                messages.append(AIMessage(content=msg.content))
        messages.append(HumanMessage(content=question))

        try:
            response = llm.invoke(messages)
            answer = response.content if hasattr(response, "content") else str(response)
            return ChatResponse(answer=answer.strip(), sources=sources, logs=[])
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Falha na sintese da resposta: {e}")

    elif destination == "HYBRID":
        search_query = get_condensed_question(question, history, llm)
        try:
            retriever = get_parent_document_retriever()
            docs = retriever.invoke(search_query)
        except Exception as e:
            print(f"[Hybrid] Falha ao acessar ChromaDB, prosseguindo com busca vazia: {e}")
            docs = []

        for doc in docs:
            content = doc.page_content
            if isinstance(content, bytes):
                content = content.decode("utf-8", errors="replace")
            elif isinstance(content, str) and (content.startswith("b'") or content.startswith('b"')):
                try:
                    content = ast.literal_eval(content).decode("utf-8", errors="replace")
                except Exception:
                    pass

            filename = doc.metadata.get("nome_arquivo", doc.metadata.get("source", "Desconhecido"))
            if filename != "Desconhecido":
                filename = os.path.basename(filename)

            page = doc.metadata.get("pagina", doc.metadata.get("page", None))
            if isinstance(page, str) and page.isdigit():
                page = int(page)

            sources.append(SourceItem(content=content, filename=filename, page=page))

        context_parts = []
        for src in sources:
            meta_header = f"[Arquivo: {src.filename}"
            if src.page is not None:
                meta_header += f", Página: {src.page}"
            meta_header += "]"
            context_parts.append(f"{meta_header}\n{src.content}")
        context_str = "\n\n---\n\n".join(context_parts)

        pandas_res = run_tabular_query(question, history)
        pandas_answer = pandas_res["answer"]
        logs = pandas_res["logs"]

        system_content = f"""Voce e o assistente de auditoria analitico do sistema 'Brain-Docs'.
Sua responsabilidade e comparar, cruzar e validar informacoes vindas de duas fontes:
1. Documentos textuais (Contexto RAG).
2. Resultados de calculos estruturados processados via Pandas no DataFrame.

Analise se os dados batem, informe discrepancias e responda a pergunta do usuario de forma clara e objetiva em Portugues do Brasil.

Contexto dos Documentos Textuais:
{context_str if context_str else "Nenhum documento textual relevante encontrado."}

Resultado do Processamento Pandas (Planilha):
{pandas_answer}
"""

        messages = [SystemMessage(content=system_content)]
        for msg in history:
            if msg.role == "user":
                messages.append(HumanMessage(content=msg.content))
            elif msg.role == "assistant":
                messages.append(AIMessage(content=msg.content))
        messages.append(HumanMessage(content=question))

        try:
            response = llm.invoke(messages)
            answer = response.content if hasattr(response, "content") else str(response)
            return ChatResponse(answer=answer.strip(), sources=sources, logs=logs)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Falha na sintese hibrida da resposta: {e}")


