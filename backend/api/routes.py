import time
import os
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File

from api.models import ChatRequest, ChatResponse, ChatMessage, SourceItem
from parsers.pdf_parser import PDFAgent
from parsers.txt_parser import TXTAgent

from data_processing.vector_ops import (
    get_parent_document_retriever,
    retrieve_relevant_documents,
    invalidate_bm25_cache
)
from data_processing.token_utils import count_tokens
from data_processing.pandas_calc import save_structured_file, get_pandas_audit_agent, run_tabular_query, get_all_dataframes
from ai_engine.llm_client import get_llm
from ai_engine.prompts import get_semantic_system_prompt, get_hybrid_system_prompt
from core.config import settings
from services.auth import get_current_user_uuid

from langchain_core.tools import Tool
from langchain_core.prompts import PromptTemplate
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
import json
import re
import ast
from pydantic import BaseModel, Field
from typing import Literal, List, Optional, Union

# GOV-2: sem esta dependência, /api/ingest e /api/chat ficam publicas — a
# segunda delas aciona um agente Pandas com allow_dangerous_code=True, ou
# seja, executa Python gerado a partir da pergunta do usuário. Toda a API
# de auditoria exige sessão autenticada.
router = APIRouter(
    prefix="/api",
    tags=["API"],
    dependencies=[Depends(get_current_user_uuid)]
)


def montar_contexto(docs, sources):
    """
    Monta o bloco de contexto entregue ao LLM e devolve `(texto, fontes_usadas)`.

    Duas responsabilidades, ambas consequencia direta do CHK-1.

    1. O cabecalho declara o INTERVALO de paginas do trecho, nao uma pagina so.
       Desde que os documentos-pai passaram a atravessar paginas, anunciar
       "Página: 1" num trecho que vai da 1 a 25 induzia o modelo a citar a
       primeira pagina do bloco como fonte de qualquer fato ali dentro. A pagina
       exata continua disponivel: os marcadores
       `--- [Documento: X | Página: N] ---` ficam embutidos no proprio texto,
       imediatamente antes do conteudo de cada pagina.

    2. O contexto e cortado no orcamento de tokens da janela, do trecho MENOS
       relevante para o mais relevante, e as fontes devolvidas sao apenas as que
       de fato entraram. Se estourar, o Ollama trunca sozinho e em silencio, e
       o que ele corta e o inicio do prompt -- justamente onde o contexto fica.
       Medido em execucao real: 10 documentos-pai somaram 14.487 tokens contra
       uma janela de 8.192, o contrato pedido foi cortado, e o modelo respondeu
       que o documento nao existia enquanto a API devolvia esse mesmo documento
       na lista de fontes. Citar fonte que o modelo nao leu e pior do que
       entregar menos fontes: e uma citacao que a resposta nao sustenta.

    O corte total continua sendo assunto da Etapa 3 (CTX-1/CTX-2, orcamento de
    tokens e limite de historico). Aqui a garantia e mais estreita: o que for
    citado foi lido, e o descarte aparece no log em vez de acontecer escondido.
    """
    orcamento = settings.OLLAMA_NUM_CTX - settings.CONTEXT_TOKEN_RESERVE

    partes, usadas, total = [], [], 0
    for doc, src in zip(docs, sources):
        inicio = doc.metadata.get("pagina_inicial")
        fim = doc.metadata.get("pagina_final")

        cabecalho = f"[Arquivo: {src.filename}"
        if inicio is not None and fim is not None and int(fim) > int(inicio):
            cabecalho += f", Páginas: {inicio}-{fim}"
        elif src.page is not None:
            cabecalho += f", Página: {src.page}"
        cabecalho += "]"

        bloco = f"{cabecalho}\n{src.content}"
        custo = count_tokens(bloco) + 4  # separador entre blocos
        if partes and total + custo > orcamento:
            break
        partes.append(bloco)
        usadas.append(src)
        total += custo

    descartados = len(sources) - len(usadas)
    if descartados:
        print(
            f"[routes] Contexto limitado ao orçamento da janela "
            f"({total}/{orcamento} tokens): {descartados} de {len(sources)} "
            f"trecho(s) menos relevante(s) não foram enviados ao modelo."
        )

    return "\n\n---\n\n".join(partes), usadas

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
            
    invalidate_bm25_cache()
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
        return _sanitize_condensed(condense_text, question)
    except Exception as e:
        print(f"Erro ao condensar pergunta: {e}")
        return question


# Preâmbulos que a LLM local costuma colar antes da pergunta reescrita. Se
# entrarem na query de busca, poluem o embedding e podem quebrar os detectores
# de página/arquivo.
_PREAMBULOS_CONDENSACAO = re.compile(
    r"^\s*(?:pergunta\s+independente|pergunta\s+reformulada|resposta|reformula(?:c|ç)[aã]o)\s*:?\s*",
    re.IGNORECASE,
)


def _sanitize_condensed(condensed: str, original: str) -> str:
    """
    Limpa a reescrita produzida pela LLM antes de usá-la como query de busca.

    A LLM local frequentemente devolve preâmbulo ("Pergunta independente: ..."),
    aspas envolvendo a frase, ou várias linhas de explicação. Esse texto ia cru
    para o retriever. Quando a reescrita sai claramente fora do esperado (vazia,
    ou desproporcionalmente longa, sinal de que a LLM explicou em vez de
    reformular), é mais seguro buscar pela pergunta original do usuário do que
    por uma paráfrase inflada.
    """
    if not condensed:
        return original

    texto = condensed.strip()
    # Se veio em várias linhas, a reformulação costuma ser a primeira não-vazia.
    linhas = [ln.strip() for ln in texto.splitlines() if ln.strip()]
    if linhas:
        texto = linhas[0]
    texto = _PREAMBULOS_CONDENSACAO.sub("", texto).strip()
    texto = texto.strip('"').strip("'").strip()

    if not texto:
        return original
    # Paráfrase muito maior que a pergunta indica explicação, não reformulação.
    if len(texto) > max(240, len(original) * 6):
        print("[Semantic] Reescrita descartada (longa demais); usando a pergunta original.")
        return original
    return texto

@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    llm = get_llm(temperature=0.0)
    question = request.question
    history = request.history or []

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

    # CTX-4: se o roteador (ou o fallback por erro acima) apontar TABULAR
    # sem nenhuma planilha carregada, a rota antiga encerrava com uma
    # não-resposta definitiva mesmo que a informação estivesse nos PDFs
    # indexados. Degradar para SEMANTIC em vez de travar nesse beco sem saída.
    if destination == "TABULAR" and not get_all_dataframes():
        print("[Roteador] TABULAR selecionado sem planilhas carregadas — reclassificando para SEMANTIC.")
        destination = "SEMANTIC"

    sources: List[SourceItem] = []
    logs: List[str] = []
    answer = ""

    if destination == "TABULAR":
        pandas_res = run_tabular_query(question, history)
        answer = pandas_res["answer"]
        logs = pandas_res["logs"]
        return ChatResponse(answer=answer, sources=[], logs=logs)

    elif destination == "SEMANTIC":
        search_query = get_condensed_question(question, history, llm)
        print(f"[Semantic] Query de busca gerada: '{search_query}'")

        try:
            docs = retrieve_relevant_documents(search_query, filter_query=question)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Falha ao recuperar documentos: {e}")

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

        context_str, sources = montar_contexto(docs, sources)

        # PRM-1: prompt fiduciário do auditor (persona NBC TA 200/240, CoT
        # probatório, saída em 4 seções) — antes desta correção, este bloco
        # usava um texto genérico de 5 linhas sem nenhuma dessas garantias.
        system_content = get_semantic_system_prompt(context_str, pergunta=question)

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
            docs = retrieve_relevant_documents(search_query, filter_query=question)
        except Exception as e:
            print(f"[Hybrid] Falha ao recuperar documentos, prosseguindo com busca vazia: {e}")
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

        context_str, sources = montar_contexto(docs, sources)

        pandas_res = run_tabular_query(question, history)
        pandas_answer = pandas_res["answer"]
        logs = pandas_res["logs"]

        # PRM-1: mesmo prompt fiduciário do fluxo SEMANTIC, adaptado para
        # cruzar o contexto documental (regra) com o resultado do Pandas (dado).
        system_content = get_hybrid_system_prompt(context_str, pandas_answer, pergunta=question)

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


