import time
import os
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import FileResponse, StreamingResponse, PlainTextResponse

from api.models import ChatRequest, ChatResponse, ChatMessage, SourceItem
from parsers.pdf_parser import PDFAgent
from parsers.txt_parser import TXTAgent

from data_processing.vector_ops import (
    Recuperacao,
    recuperar_documentos,
    invalidate_bm25_cache
)
from data_processing import ingest_control
from data_processing.vigencia import (
    ContextoVigencia, DataReferencia, aviso_de_contexto, data_de_referencia, e_desvio,
)
from data_processing.vigencia_acervo import aplicar_versao_vigente, avaliar_documentos_seguro, normas_do_acervo
from data_processing.ceticismo import NormasDoAcervo
from data_processing.document_ops import caminho_do_documento, remover_documento
from data_processing.ingest_control import IngestCancelled, IngestEmAndamento
from data_processing.token_utils import count_tokens
from data_processing.pandas_calc import save_structured_file, get_pandas_audit_agent, run_tabular_query, get_all_dataframes
from data_processing.reproducibility import (
    DossieAdulterado,
    DossieConsulta,
    ParametrosExecucao,
    EtapaExecucao,
    ReexecucaoImpossivel,
    construir_documento_consultado,
    contar_dossies,
    salvar_dossie,
    obter_dossie,
    listar_dossies,
    verificar_integridade,
    exportar_dossie_markdown,
    reexecutar_consulta,
    _calcular_sha256,
)
from ai_engine.llm_client import get_llm, isolar_sintese, obter_digest_modelo
from ai_engine.prompts import (
    ARQUIVO_CALCULO,
    bloco_alerta_vigencia,
    detectar_referencias_nao_evidenciadas,
    get_semantic_system_prompt,
    get_hybrid_system_prompt,
)
from ai_engine.parecer import (
    SCHEMA_PARECER,
    ParecerVerificado,
    Rascunho,
    ResultadoSintese,
    TrechoContexto,
    finalizar_sintese,
    parecer_sem_documentos,
    renderizar_markdown,
    sintetizar,
)
from ai_engine.analises import Analise, contexto_extra, limpar, preparar_analise_segura
from api.janela import conferir_janela, orcamento_do_contexto, preparar_historico
from core.config import settings
from dataclasses import dataclass, field

from langchain_core.tools import Tool
from langchain_core.prompts import PromptTemplate
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
import json
import re
import ast
from pydantic import BaseModel, Field
from typing import Literal, List, Optional, Union

# API de auditoria local (sem exigência de login para execução desktop local monousuário).
router = APIRouter(
    prefix="/api",
    tags=["API"]
)


def montar_contexto(docs, sources, orcamento: Optional[int] = None, avisos: Optional[dict] = None):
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

    CTX-1 (Etapa 3): `orcamento` vem contado por consulta
    (`api.janela.orcamento_do_contexto`: janela menos resposta, margem,
    instrucoes, historico e pergunta). Sem ele vale a reserva fixa antiga
    (`CONTEXT_TOKEN_RESERVE`), mantida so para quem chama sem orcamento.
    """
    if orcamento is None:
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
        # Diferencial #2: o aviso de vigência fica colado ao documento, onde o modelo o lê ao citá-lo.
        aviso = (avisos or {}).get(src.filename)
        if aviso:
            cabecalho += f"\n{aviso}"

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

def _indexar_arquivo(file: UploadFile, agent_class) -> dict:
    """
    Indexa um arquivo garantindo que NUNCA sobre um documento pela metade.

    O indice e gravado em lotes, entao uma falha, um cancelamento ou uma queda
    no meio deixa fatias de um arquivo incompleto -- que a busca passaria a usar
    e que o modelo trataria como o documento inteiro. Por isso qualquer saida
    que nao seja "indexou por completo" purga tudo do arquivo (indice,
    coordenadas e a copia do upload) antes de devolver a resposta.
    """
    nome = file.filename
    try:
        with ingest_control.indexando(nome) as controle:
            try:
                agent = agent_class(file)
                res = agent.process(controle.verificar)
                res["filename"] = nome
                if res.get("status") == "success":
                    controle.verificar()
                    controle.encerrar_limpo()
                    return res
                motivo = res
            except IngestCancelled:
                motivo = {
                    "filename": nome,
                    "status": "cancelled",
                    "message": "Importacao cancelada; nada foi mantido no acervo.",
                    "pages_processed": 0,
                }
            except Exception as e:
                motivo = {
                    "filename": nome,
                    "status": "error",
                    "message": f"Falha ao processar arquivo: {str(e)}",
                    "pages_processed": 0,
                }

            # Chegou aqui: nao terminou. Purga ANTES de soltar a trava do nome e
            # so entao declara o indice limpo; se a purga falhar o diario fica e
            # a proxima subida do backend tenta de novo.
            try:
                remover_documento(nome)
                controle.encerrar_limpo()
            except Exception as e:
                print(f"[ingest] Falha ao limpar '{nome}' apos importacao nao concluida: {e}")
                motivo = {
                    **motivo,
                    "message": f"{motivo.get('message', '')} (a limpeza do que foi indexado falhou: {e})",
                }
            motivo.setdefault("filename", nome)
            return motivo
    except IngestEmAndamento:
        return {
            "filename": nome,
            "status": "error",
            "message": "Este arquivo ja esta sendo importado ou removido; aguarde terminar.",
            "pages_processed": 0,
        }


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

        results.append(_indexar_arquivo(file, agent_class))

    # Depois de soltar a trava de cada arquivo: o BM25 reconstruido aqui ja ve o
    # estado final (indexado por inteiro ou purgado), nunca o intermediario.
    invalidate_bm25_cache()
    return {"status": "success", "message": f"{len(files)} arquivos processados.", "results": results}


@router.delete("/documents")
def remover_documento_importado(filename: str = Query(..., min_length=1)):
    """
    Remove um documento do acervo -- inclusive cancelando a indexacao dele se
    ainda estiver em curso.

    A resposta so volta depois que a indexacao cancelada parou e o documento foi
    apagado de todos os stores; 200 significa "nao ha mais rastro de `filename`".
    Idempotente: remover um nome que nao existe tambem e 200 (com contadores
    zerados), para a tela poder repetir a chamada depois de uma falha de rede.
    """
    nome = filename.strip()
    if not nome:
        raise HTTPException(status_code=422, detail="Nome de arquivo vazio.")

    estava_indexando = ingest_control.solicitar_cancelamento(nome)
    try:
        with ingest_control.exclusivo(nome, settings.INGEST_CANCEL_TIMEOUT):
            relatorio = remover_documento(nome)
            ingest_control.limpar_diario(nome)
    except TimeoutError:
        raise HTTPException(
            status_code=409,
            detail="A importacao ainda esta parando. Tente remover novamente em instantes.",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Falha ao remover '{nome}': {e}")

    return {
        "status": "success",
        "filename": nome,
        "indexacao_cancelada": estava_indexando,
        **relatorio,
    }


@router.get("/documents/file")
def abrir_documento_importado(filename: str = Query(..., min_length=1)):
    """
    O PDF indexado, para o leitor de documentos da tela (Etapa 4).

    Serve a copia que a ingestao leu (`DATA_DIR`): e dela que sairam o texto que
    o modelo recebeu e as coordenadas do destaque, entao e ela que precisa
    aparecer sob o destaque. So PDF -- os demais tipos nao tem pagina nem
    coordenada para mostrar. O nome nunca vira caminho sem a checagem de
    contencao (`caminho_do_documento`); o que nao estiver na pasta do acervo e
    404, sem dizer se existe em outro lugar do disco.
    """
    nome = filename.strip()
    if not nome.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Só documentos PDF podem ser abertos no leitor.")
    caminho = caminho_do_documento(nome)
    if caminho is None:
        raise HTTPException(status_code=404, detail=f"O documento '{nome}' não está no acervo.")
    # `no-store`: reimportar um arquivo com o mesmo nome substitui a copia, e o
    # leitor nao pode mostrar a versao antiga sob coordenadas da nova.
    return FileResponse(
        caminho,
        media_type="application/pdf",
        filename=os.path.basename(caminho),
        content_disposition_type="inline",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/documents/papeis")
def papeis_dos_documentos(documentos: List[str] = Query(default=[])):
    """
    O papel PADRÃO de cada documento nas análises dos diferenciais #4 e #5
    (`data_processing/papeis.py`): referência (a regra) ou examinado (o que se
    confere), com o motivo. A tela mostra e deixa o auditor trocar; a escolha
    dele vai em `papeis` na consulta e vence o padrão.
    """
    from data_processing.papeis import papeis_do_acervo

    nomes = [d.strip() for d in documentos if d and d.strip()]
    return {"papeis": papeis_do_acervo(nomes).como_dict()}


@router.get("/documents")
def listar_documentos_indexados():
    """Arquivos presentes no indice (para conferir remocoes) e os ainda em indexacao."""
    from data_processing.vector_ops import _store

    nomes = set()
    for key in list(_store.yield_keys()):
        doc = _store.mget([key])[0]
        if doc and (doc.metadata or {}).get("nome_arquivo"):
            nomes.add(doc.metadata["nome_arquivo"])
    return {
        "indexados": sorted(nomes),
        "em_indexacao": sorted(ingest_control.nomes_em_indexacao()),
    }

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

# BUG-COND-3: quando a pergunta já é independente, o llama3.1:8b às vezes não a
# devolve -- comenta a tarefa ("A pergunta de acompanhamento já é independente
# e não requer reformulação. Portanto, a resposta é:"). Essa frase passava pelo
# saneamento e virava a query de busca. Linha assim não é pergunta nenhuma.
_META_COMENTARIO_CONDENSACAO = re.compile(
    r"pergunta\s+de\s+acompanhamento"
    r"|j[aá]\s+(?:[eé]|est[aá])\s+(?:uma\s+)?(?:pergunta\s+)?independente"
    r"|n[aã]o\s+(?:precisa|requer|necessita)\s+(?:ser\s+)?(?:de\s+)?reformula"
    r"|n[aã]o\s+h[aá]\s+necessidade\s+de\s+reformula"
    r"|a\s+resposta\s+[eé]\s*:?\s*$",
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

    # Se veio em várias linhas, a reformulação costuma ser a primeira não-vazia
    # -- desde que não seja comentário da LLM sobre a própria tarefa (BUG-COND-3).
    linhas = [ln.strip() for ln in condensed.strip().splitlines() if ln.strip()]
    linhas = [ln for ln in linhas if not _META_COMENTARIO_CONDENSACAO.search(ln)]
    if not linhas:
        print("[Semantic] Reescrita era comentário sobre a tarefa; usando a pergunta original.")
        return original
    texto = _PREAMBULOS_CONDENSACAO.sub("", linhas[0]).strip()
    texto = texto.strip('"').strip("'").strip()

    if not texto:
        return original
    # Paráfrase muito maior que a pergunta indica explicação, não reformulação.
    if len(texto) > max(240, len(original) * 6):
        print("[Semantic] Reescrita descartada (longa demais); usando a pergunta original.")
        return original
    return texto

def _fontes_dos_documentos(docs) -> List[SourceItem]:
    """
    Converte os documentos recuperados em `SourceItem`.

    Extraido de dentro do `chat` porque o fluxo SEMANTIC, o HYBRID e agora o
    streaming faziam esta mesma conversao copiada tres vezes.
    """
    fontes: List[SourceItem] = []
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

        fontes.append(SourceItem(content=content, filename=filename, page=page))
    return fontes


AVISO_CORTE = (
    "\n\n---\n*Parecer interrompido: o modelo atingiu o limite de {n} tokens de "
    "resposta (`OLLAMA_NUM_PREDICT`). O texto acima está incompleto — refaça a "
    "pergunta de forma mais específica.*"
)


def _foi_cortada(mensagem) -> bool:
    """
    O Ollama devolve `done_reason: "length"` quando a geração para no teto de
    `num_predict` (e `"stop"` quando o modelo termina sozinho). Parecer cortado
    no meio precisa ser declarado como tal -- um texto truncado lido como
    completo é pior que nenhum texto.
    """
    meta = getattr(mensagem, "response_metadata", None) or {}
    return meta.get("done_reason") == "length"


def _aviso_corte() -> str:
    return AVISO_CORTE.format(n=settings.OLLAMA_NUM_PREDICT)


def _mensagens(system_content: str, question: str, history: List[ChatMessage]):
    """Monta a conversa entregue ao modelo (sistema + histórico + pergunta)."""
    messages = [SystemMessage(content=system_content)]
    for msg in history:
        if msg.role == "user":
            messages.append(HumanMessage(content=msg.content))
        elif msg.role == "ai":
            messages.append(AIMessage(content=msg.content))
    messages.append(HumanMessage(content=question))
    return messages


def rotear_pergunta(question: str, history: List[ChatMessage], llm, escopo: Optional[set] = None):
    """
    Decide a ferramenta (TABULAR/SEMANTIC/HYBRID) e aplica o fallback do CTX-4.
    Devolve `(destino, justificativa)`; a justificativa vai para o dossiê de
    reprodutibilidade.

    Era o primeiro bloco do `chat`; virou função para que a rota de streaming
    use exatamente o mesmo roteamento, e não uma cópia que envelhece sozinha.
    `escopo` (REC-9): "há planilha?" vale para as planilhas DA AUDITORIA.
    """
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
    if destination == "TABULAR" and not get_all_dataframes(escopo):
        print("[Roteador] TABULAR selecionado sem planilhas carregadas — reclassificando para SEMANTIC.")
        destination = "SEMANTIC"
        reasoning = f"{reasoning} (reclassificado para SEMANTIC: sem planilhas carregadas)"

    return destination, reasoning


@router.get("/status")
def status():
    """
    Modelos em uso, para a tela dizer a verdade sobre o que está rodando.

    O nome do modelo era escrito à mão no frontend ("llama3.1") e ficaria
    errado a cada troca de modelo. Também serve de checagem de "backend no ar".
    """
    return {
        "llm": settings.OLLAMA_LLM_MODEL,
        "embeddings": settings.OLLAMA_EMBEDDING_MODEL,
        "num_ctx": settings.OLLAMA_NUM_CTX,
        "num_predict": settings.OLLAMA_NUM_PREDICT,
    }


TEMPERATURA_CONSULTA = 0.0


def _etapa(nome: str, t0: float, detalhes: Optional[dict] = None) -> EtapaExecucao:
    """Etapa do dossiê com a duração medida desde `t0` (`time.perf_counter()`)."""
    return EtapaExecucao(
        etapa=nome,
        duracao_ms=int((time.perf_counter() - t0) * 1000),
        detalhes=detalhes,
    )


def _inteiro(valor) -> Optional[int]:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


@dataclass
class PromptSintese:
    """Tudo o que a síntese precisa, montado do mesmo jeito para `/chat`, o stream e a reexecução."""
    system_content: str
    docs: list
    sources: List[SourceItem]
    contexto: List[TrechoContexto]
    refs: List[str]
    janela: dict = field(default_factory=dict)
    # Diferencial #2: a vigência dos documentos que entraram no contexto, na data de referência.
    vigencia: Optional[ContextoVigencia] = None
    # Diferencial #5: as normas que a auditoria tem como documento próprio.
    normas: Optional[NormasDoAcervo] = None


def montar_prompt_sintese(destination: str, question: str, historico: List[ChatMessage], docs,
                          pandas_answer: Optional[str] = None,
                          ref: Optional[DataReferencia] = None,
                          escopo: Optional[set] = None,
                          versoes: Optional[list] = None,
                          analise: Optional[Analise] = None) -> PromptSintese:
    """
    Prompt de sistema da síntese, com o contexto documental cortado no
    orçamento CONTADO para esta consulta (CTX-1), e os trechos exatos que
    entraram — é contra eles que a verificação das citações confere (PRM-3).

    Diferencial #2: a vigência é conferida na data de referência (`ref`; sem
    ela, a que a pergunta ancora ou hoje) e o alerta, quando há, entra no
    prompt. O orçamento conta o alerta dos documentos que PODEM entrar; o
    prompt final leva só o dos que de fato entraram.

    Diferenciais #1, #4 e #5: com `analise`, `docs` são as unidades que a
    análise leu, o bloco dela entra no prompt como fato apurado e o resultado
    citável (a reconciliação) entra no contexto conferido.
    """
    hibrido = destination == "HYBRID" and analise is None
    bloco = analise.bloco if analise is not None else ""
    ref = ref or data_de_referencia(question)
    previa = avaliar_documentos_seguro(docs, ref, escopo, versoes)
    alerta_previa = bloco_alerta_vigencia(previa)
    avisos = {i.arquivo: aviso_de_contexto(i, ref) for i in previa.itens if e_desvio(i, ref)}
    if hibrido:
        sem_contexto = get_hybrid_system_prompt("", pandas_answer or "", pergunta=question, alerta_vigencia=alerta_previa)
    else:
        sem_contexto = get_semantic_system_prompt("", pergunta=question, alerta_vigencia=alerta_previa, bloco_analise=bloco)
    orcamento = orcamento_do_contexto(sem_contexto, historico, question)

    context_str, sources = montar_contexto(docs, _fontes_dos_documentos(docs), orcamento=orcamento, avisos=avisos)
    usados = list(docs[:len(sources)])  # `montar_contexto` corta um prefixo da lista

    vigencia = avaliar_documentos_seguro(usados, ref, escopo, versoes)
    alerta = bloco_alerta_vigencia(vigencia)
    if hibrido:
        system_content = get_hybrid_system_prompt(context_str, pandas_answer or "", pergunta=question, alerta_vigencia=alerta)
        refs = detectar_referencias_nao_evidenciadas(question, "\n".join([context_str or "", pandas_answer or ""]))
    else:
        system_content = get_semantic_system_prompt(context_str, pergunta=question, alerta_vigencia=alerta, bloco_analise=bloco)
        refs = detectar_referencias_nao_evidenciadas(question, context_str)

    contexto = [
        TrechoContexto(
            arquivo=src.filename, conteudo=src.content,
            pagina_inicial=_inteiro((doc.metadata or {}).get("pagina_inicial", src.page)),
            pagina_final=_inteiro((doc.metadata or {}).get("pagina_final", src.page)),
        )
        for doc, src in zip(usados, sources)
    ]
    if hibrido and pandas_answer:
        contexto.append(TrechoContexto(arquivo=ARQUIVO_CALCULO, conteudo=pandas_answer))
    if analise is not None:
        contexto.extend(contexto_extra(analise.dados))
        analise.marcar_contexto(len(usados))

    janela = {"orcamento_contexto_cl100k": orcamento, **conferir_janela(system_content, historico, question)}
    return PromptSintese(system_content, usados, sources, contexto, refs, janela, vigencia, normas_do_acervo(escopo))


def parecer_da_analise_sem_modelo(analise: Analise):
    """`(markdown, parecer)` quando a análise não tem o que perguntar ao modelo (nenhuma ocorrência, falta referência)."""
    parecer = analise.sem_modelo
    parecer.analise = limpar(dict(parecer.analise or analise.dados))
    return renderizar_markdown(parecer), parecer


def _com_aviso_de_falha(answer: str, parecer: Optional[ParecerVerificado], aviso: Optional[str], cortada: bool = False) -> str:
    """A análise pedida falhou e a consulta seguiu pela busca comum: o parecer diz isso no topo."""
    if not aviso or parecer is None:
        return answer
    parecer.ajustes.insert(0, aviso)
    return renderizar_markdown(parecer) + (_aviso_corte() if cortada else "")


def parecer_de_abstencao(question: str):
    """`(markdown, parecer)` da abstenção sem documento pertinente (REC-2), sem chamar o modelo."""
    parecer = parecer_sem_documentos(detectar_referencias_nao_evidenciadas(question, ""))
    return renderizar_markdown(parecer), parecer


def parecer_de_auditoria_vazia(question: str):
    """`(markdown, parecer)` da abstenção de uma auditoria sem documentos (REC-9): nem roteia nem busca."""
    parecer = parecer_sem_documentos(detectar_referencias_nao_evidenciadas(question, ""), auditoria_vazia=True)
    return renderizar_markdown(parecer), parecer


def escopo_da_requisicao(request: ChatRequest) -> Optional[set]:
    """
    Os arquivos que esta consulta pode usar (REC-9): os da auditoria, como a tela
    os listou. None = o índice inteiro (cliente que não informa a auditoria).
    """
    if request.documentos is None:
        return None
    return {nome.strip() for nome in request.documentos if nome and nome.strip()}


def _recuperar(search_query: str, question: str, destination: str, escopo: Optional[set] = None,
               ref: Optional[DataReferencia] = None) -> Recuperacao:
    try:
        rec = recuperar_documentos(search_query, filter_query=question, escopo=escopo)
        # Diferencial #2: a norma que estava em vigor na data entra na frente da revogada.
        return aplicar_versao_vigente(rec, ref or data_de_referencia(question), escopo,
                                      recuperar_documentos, search_query, question)
    except Exception as e:
        if destination == "SEMANTIC":
            raise
        print(f"[chat] Falha ao recuperar documentos, prosseguindo com busca vazia: {e}")
        return Recuperacao(docs=[], degradacoes=[f"recuperação indisponível: {e}"])


def _detalhes_busca(rec: Recuperacao) -> dict:
    return {"encontrados": len(rec.candidatos), "pertinentes": len(rec.docs), "recuperacao": rec.resumo()}


def _registrar_dossie(
    *,
    question: str,
    history: List[ChatMessage],
    destination: str,
    reasoning: str,
    resposta: str,
    etapas: List[EtapaExecucao],
    inicio_total: float,
    search_query: Optional[str] = None,
    docs=(),
    sources=(),
    system_content: str = "",
    cortada: bool = False,
    resposta_bruta: Optional[str] = None,
    parecer: Optional[ParecerVerificado] = None,
    escopo: Optional[set] = None,
    formato: Optional[dict] = None,
) -> Optional[str]:
    """
    Grava o dossiê de reprodutibilidade (Diferencial #3) e devolve o `query_id`.

    Um único ponto de gravação para `chat` e `chat_stream` (eram quatro blocos
    copiados). Decisão: se a gravação falhar, o parecer JÁ gerado é entregue
    mesmo assim, o erro vai para o log e `query_id` sai `None` — perder uma
    resposta de 1-2 minutos por falha de disco seria pior para o usuário do que
    uma consulta sem registro, e a tela/laudo mostram a ausência do ID.

    `history` é o histórico que FOI enviado ao modelo (já preparado, CTX-2): é
    o que a reexecução precisa reenviar. Desde a Etapa 3 o dossiê guarda também
    o JSON cru do modelo, o parecer conferido e o esquema da saída (PRM-3); desde
    o REC-9, os documentos da auditoria que a busca podia usar (`escopo`).
    """
    try:
        dossie = DossieConsulta(
            pergunta_original=question,
            historico=[{"role": h.role, "content": h.content} for h in history],
            pergunta_condensada=search_query,
            destination=destination,
            reasoning_roteamento=reasoning,
            parametros=ParametrosExecucao(
                llm_model=settings.OLLAMA_LLM_MODEL,
                embedding_model=settings.OLLAMA_EMBEDDING_MODEL,
                temperature=TEMPERATURA_CONSULTA,
                num_ctx=settings.OLLAMA_NUM_CTX,
                num_predict=settings.OLLAMA_NUM_PREDICT,
                system_prompt_sha256=_calcular_sha256(system_content) if system_content else "",
                llm_digest=obter_digest_modelo(settings.OLLAMA_LLM_MODEL),
                # A análise do #5 pede um esquema próprio (as avaliações): o gravado é o que o modelo recebeu.
                formato_saida=(formato or SCHEMA_PARECER) if system_content and resposta_bruta is not None else None,
            ),
            documentos_consultados=[
                construir_documento_consultado(doc, src) for doc, src in zip(docs, sources)
            ],
            system_prompt=system_content,
            resposta=resposta,
            foi_cortada=cortada,
            etapas=etapas,
            tempo_total_ms=int((time.perf_counter() - inicio_total) * 1000),
            resposta_bruta=resposta_bruta,
            parecer_estruturado=parecer.model_dump() if parecer else None,
            escopo=sorted(escopo) if escopo is not None else None,
        )
        return salvar_dossie(dossie)
    except Exception as e:
        print(f"[reproducibility] FALHA ao gravar o dossiê; o parecer foi entregue SEM registro de auditoria: {e}")
        return None


MOTIVO_AUDITORIA_VAZIA = "Auditoria sem documentos importados: o sistema se absteve sem rotear nem buscar (REC-9)."


@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    inicio_total = time.perf_counter()
    llm = get_llm(temperature=TEMPERATURA_CONSULTA)
    question = request.question
    # CTX-2: o histórico é preparado uma vez e é o mesmo para tudo daqui em diante.
    preparado = preparar_historico(request.history, question)
    history = preparado.mensagens
    # REC-9: a consulta só usa os documentos da auditoria.
    escopo = escopo_da_requisicao(request)
    # Diferencial #2: a data da transação, da PERGUNTA ORIGINAL (a reescrita da
    # LLM pode trocar datas, como trocava arquivo e página no BUG-COND-1).
    ref = data_de_referencia(question, request.data_referencia)

    if escopo is not None and not escopo:
        answer, parecer = parecer_de_auditoria_vazia(question)
        query_id = _registrar_dossie(
            question=question, history=history, destination="SEMANTIC", reasoning=MOTIVO_AUDITORIA_VAZIA,
            resposta=answer, etapas=[], inicio_total=inicio_total, parecer=parecer, escopo=escopo,
        )
        return ChatResponse(answer=answer, sources=[], logs=[], query_id=query_id, parecer=parecer.model_dump())

    # Diferenciais #1, #4 e #5: a pergunta (ORIGINAL) pede uma análise do acervo
    # inteiro? Reconhecida por código, sem roteador nem reescrita da LLM.
    t0 = time.perf_counter()
    analise, falha_analise = preparar_analise_segura(question, escopo, request.papeis)
    if analise is not None:
        etapas = [_etapa("analisando", t0, analise.resumo())]
        destination, reasoning = analise.destination, f"Análise determinística: {analise.rotulo}."
        if analise.sem_modelo is not None:
            answer, parecer = parecer_da_analise_sem_modelo(analise)
            query_id = _registrar_dossie(
                question=question, history=history, destination=destination, reasoning=reasoning,
                resposta=answer, etapas=etapas, inicio_total=inicio_total, parecer=parecer, escopo=escopo,
            )
            return ChatResponse(answer=answer, sources=[], logs=[], query_id=query_id, parecer=parecer.model_dump())
        prompt = montar_prompt_sintese(destination, question, history, analise.documentos, ref=ref, escopo=escopo,
                                       analise=analise)
        t0 = time.perf_counter()
        isolar_sintese()
        try:
            res = sintetizar(llm, _mensagens(prompt.system_content, question, history), prompt.contexto, prompt.refs,
                             _aviso_corte(), formato=analise.formato, pergunta=question, vigencia=prompt.vigencia,
                             normas=prompt.normas, analise=analise.dados)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Falha na sintese da resposta: {e}")
        etapas.append(_etapa("gerando", t0, {"janela": prompt.janela, "modelo": res.metadados}))
        query_id = _registrar_dossie(
            question=question, history=history, destination=destination, reasoning=reasoning,
            resposta=res.markdown, etapas=etapas, inicio_total=inicio_total, docs=prompt.docs,
            sources=prompt.sources, system_content=prompt.system_content, cortada=res.cortada,
            resposta_bruta=res.bruto, parecer=res.parecer, escopo=escopo, formato=analise.formato,
        )
        return ChatResponse(answer=res.markdown, sources=prompt.sources, logs=[], query_id=query_id,
                            parecer=res.parecer.model_dump() if res.parecer else None)

    t0 = time.perf_counter()
    destination, reasoning = rotear_pergunta(question, history, llm, escopo)
    etapas = [_etapa("roteando", t0, {"destination": destination, "historico": preparado.resumo()})]

    sources: List[SourceItem] = []
    logs: List[str] = []
    answer = ""
    docs = []
    search_query = None
    system_content = ""
    cortada = False
    bruto: Optional[str] = None
    parecer: Optional[ParecerVerificado] = None

    if destination == "TABULAR":
        t0 = time.perf_counter()
        pandas_res = run_tabular_query(question, history, escopo)
        etapas.append(_etapa("calculando", t0))
        answer = pandas_res["answer"]
        logs = pandas_res["logs"]
    else:
        t0 = time.perf_counter()
        search_query = get_condensed_question(question, history, llm)
        etapas.append(_etapa("reescrevendo", t0))
        print(f"[{destination.title()}] Query de busca gerada: '{search_query}'")

        t0 = time.perf_counter()
        try:
            rec = _recuperar(search_query, question, destination, escopo, ref)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Falha ao recuperar documentos: {e}")
        etapas.append(_etapa("buscando", t0, _detalhes_busca(rec)))

        if destination == "SEMANTIC" and rec.abstencao:
            # REC-2: nenhum documento pertinente. O sistema se abstém sem chamar o modelo.
            answer, parecer = parecer_de_abstencao(question)
        else:
            pandas_answer = None
            if destination == "HYBRID":
                t0 = time.perf_counter()
                pandas_res = run_tabular_query(question, history, escopo)
                pandas_answer = pandas_res["answer"]
                logs = pandas_res["logs"]
                etapas.append(_etapa("calculando", t0))

            # PRM-1: prompt fiduciário do auditor; PRM-3: saída em JSON conferida.
            prompt = montar_prompt_sintese(destination, question, history, rec.docs, pandas_answer,
                                           ref=ref, escopo=escopo, versoes=rec.versoes)
            docs, sources, system_content = prompt.docs, prompt.sources, prompt.system_content

            t0 = time.perf_counter()
            # Diferencial #3: a síntese parte do zero, como na reexecução (ver
            # `isolar_sintese`), senão o mesmo prompt pode render outro parecer.
            isolar_sintese()
            try:
                res = sintetizar(llm, _mensagens(system_content, question, history),
                                 prompt.contexto, prompt.refs, _aviso_corte(), pergunta=question,
                                 vigencia=prompt.vigencia, normas=prompt.normas)
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Falha na sintese da resposta: {e}")
            answer, parecer, bruto, cortada = res.markdown, res.parecer, res.bruto, res.cortada
            etapas.append(_etapa("gerando", t0, {"janela": prompt.janela, "modelo": res.metadados}))

    answer = _com_aviso_de_falha(answer, parecer, falha_analise, cortada)
    query_id = _registrar_dossie(
        question=question, history=history, destination=destination, reasoning=reasoning,
        resposta=answer, etapas=etapas, inicio_total=inicio_total,
        search_query=search_query, docs=docs, sources=sources,
        system_content=system_content, cortada=cortada, resposta_bruta=bruto, parecer=parecer,
        escopo=escopo,
    )
    return ChatResponse(answer=answer, sources=sources, logs=logs, query_id=query_id,
                        parecer=parecer.model_dump() if parecer else None)


def _sse(tipo: str, **payload) -> str:
    """Formata um evento Server-Sent Events (uma linha `data:` + linha vazia)."""
    return "data: " + json.dumps({"type": tipo, **payload}, ensure_ascii=False) + "\n\n"


@router.post("/chat/stream")
def chat_stream(request: ChatRequest):
    """
    Mesma resposta de `/api/chat`, entregue em pedacos conforme o modelo gera.

    Motivo: a rota sincrona leva de 30s a 2min e a tela nao tinha como mostrar
    progresso -- o campo apenas travava, e o usuario nao sabia se o sistema
    estava trabalhando ou travado. Aqui cada etapa lenta ANTES da geracao
    (roteamento, reescrita da pergunta, busca no acervo, calculo tabular) vira
    um evento `status`, e o texto do parecer vira uma sequencia de `token`.

    Desde a Etapa 3 (PRM-3) o modelo gera JSON: os `token` sao o RASCUNHO do
    parecer em markdown, montado do JSON parcial e que so cresce por acrescimo
    (`ai_engine.parecer.Rascunho`). O parecer final -- conferido contra os
    documentos, com paginas corrigidas e a Relacao de Evidencias -- vem no
    `done`, em `answer` (markdown) e `parecer` (estruturado), e substitui o
    rascunho na tela.

    O fluxo e o mesmo da rota sincrona por construcao: as duas usam
    `preparar_historico`, `rotear_pergunta`, `get_condensed_question`,
    `recuperar_documentos`, `montar_prompt_sintese` e `finalizar_sintese`. A
    rota TABULAR nao streama: o agente Pandas roda um loop ReAct e so tem
    resposta no fim -- nesse caso sai um `token` unico, em vez de fingir
    digitacao progressiva de um texto que ja estava pronto.
    """
    question = request.question
    preparado = preparar_historico(request.history, question)
    history = preparado.mensagens
    # REC-9: a consulta só usa os documentos da auditoria.
    escopo = escopo_da_requisicao(request)
    # Diferencial #2: a data da transação, da pergunta original (ver `chat`).
    ref = data_de_referencia(question, request.data_referencia)

    def eventos():
        inicio_total = time.perf_counter()
        etapas: List[EtapaExecucao] = []
        try:
            if escopo is not None and not escopo:
                # REC-9: auditoria sem documentos — nada a rotear nem a buscar.
                answer, parecer = parecer_de_auditoria_vazia(question)
                yield _sse("token", text=answer)
                query_id = _registrar_dossie(
                    question=question, history=history, destination="SEMANTIC",
                    reasoning=MOTIVO_AUDITORIA_VAZIA, resposta=answer, etapas=etapas,
                    inicio_total=inicio_total, parecer=parecer, escopo=escopo,
                )
                yield _sse("done", sources=[], logs=[], query_id=query_id,
                           answer=answer, parecer=parecer.model_dump())
                return

            llm = get_llm(temperature=TEMPERATURA_CONSULTA)

            # Diferenciais #1, #4 e #5: análise do acervo inteiro, reconhecida na pergunta original.
            t0 = time.perf_counter()
            analise, falha_analise = preparar_analise_segura(question, escopo, request.papeis)
            if analise is not None:
                yield _sse("status", stage="analisando", analise=analise.tipo)
                etapas.append(_etapa("analisando", t0, analise.resumo()))
                destination, reasoning = analise.destination, f"Análise determinística: {analise.rotulo}."
                if analise.sem_modelo is not None:
                    answer, parecer = parecer_da_analise_sem_modelo(analise)
                    yield _sse("token", text=answer)
                    query_id = _registrar_dossie(
                        question=question, history=history, destination=destination, reasoning=reasoning,
                        resposta=answer, etapas=etapas, inicio_total=inicio_total, parecer=parecer, escopo=escopo,
                    )
                    yield _sse("done", sources=[], logs=[], query_id=query_id, answer=answer, parecer=parecer.model_dump())
                    return
                prompt = montar_prompt_sintese(destination, question, history, analise.documentos, ref=ref,
                                               escopo=escopo, analise=analise)
                yield _sse("status", stage="gerando", fontes=len(prompt.sources))
                t0 = time.perf_counter()
                isolar_sintese()
                rascunho, cortada, metadados = Rascunho(), False, {}
                for pedaco in llm.stream(_mensagens(prompt.system_content, question, history), format=analise.formato or SCHEMA_PARECER):
                    conteudo = getattr(pedaco, "content", "")
                    novo = rascunho.alimentar(conteudo) if isinstance(conteudo, str) and conteudo else ""
                    if novo:
                        yield _sse("token", text=novo)
                    cortada = cortada or _foi_cortada(pedaco)
                    meta = getattr(pedaco, "response_metadata", None) or {}
                    metadados.update({k: meta[k] for k in ("prompt_eval_count", "eval_count", "done_reason") if k in meta})
                res = finalizar_sintese(rascunho.bruto, cortada, prompt.contexto, prompt.refs, _aviso_corte(), metadados,
                                        pergunta=question, vigencia=prompt.vigencia, normas=prompt.normas, analise=analise.dados)
                etapas.append(_etapa("gerando", t0, {"janela": prompt.janela, "modelo": metadados}))
                query_id = _registrar_dossie(
                    question=question, history=history, destination=destination, reasoning=reasoning,
                    resposta=res.markdown, etapas=etapas, inicio_total=inicio_total, search_query=None,
                    docs=prompt.docs, sources=prompt.sources, system_content=prompt.system_content,
                    cortada=res.cortada, resposta_bruta=res.bruto, parecer=res.parecer, escopo=escopo,
                    formato=analise.formato,
                )
                yield _sse("done", sources=[s.model_dump() for s in prompt.sources], logs=[], query_id=query_id,
                           answer=res.markdown, parecer=res.parecer.model_dump() if res.parecer else None)
                return

            yield _sse("status", stage="roteando")
            t0 = time.perf_counter()
            destination, reasoning = rotear_pergunta(question, history, llm, escopo)
            etapas.append(_etapa("roteando", t0, {"destination": destination, "historico": preparado.resumo()}))
            yield _sse("status", stage="roteado", destination=destination)

            logs: List[str] = []

            if destination == "TABULAR":
                yield _sse("status", stage="calculando")
                t0 = time.perf_counter()
                pandas_res = run_tabular_query(question, history, escopo)
                etapas.append(_etapa("calculando", t0))
                yield _sse("token", text=pandas_res["answer"])

                query_id = _registrar_dossie(
                    question=question, history=history, destination=destination,
                    reasoning=reasoning, resposta=pandas_res["answer"],
                    etapas=etapas, inicio_total=inicio_total, escopo=escopo,
                )
                yield _sse("done", sources=[], logs=pandas_res["logs"], query_id=query_id,
                           answer=pandas_res["answer"], parecer=None)
                return

            yield _sse("status", stage="reescrevendo")
            t0 = time.perf_counter()
            search_query = get_condensed_question(question, history, llm)
            etapas.append(_etapa("reescrevendo", t0))
            print(f"[Stream] Query de busca gerada: '{search_query}'")

            yield _sse("status", stage="buscando")
            t0 = time.perf_counter()
            rec = _recuperar(search_query, question, destination, escopo, ref)
            etapas.append(_etapa("buscando", t0, _detalhes_busca(rec)))

            if destination == "SEMANTIC" and rec.abstencao:
                # REC-2: nenhum documento pertinente; abstenção sem chamar o modelo.
                answer, parecer = parecer_de_abstencao(question)
                answer = _com_aviso_de_falha(answer, parecer, falha_analise)
                yield _sse("token", text=answer)
                query_id = _registrar_dossie(
                    question=question, history=history, destination=destination,
                    reasoning=reasoning, resposta=answer, etapas=etapas,
                    inicio_total=inicio_total, search_query=search_query, parecer=parecer,
                    escopo=escopo,
                )
                yield _sse("done", sources=[], logs=[], query_id=query_id,
                           answer=answer, parecer=parecer.model_dump())
                return

            pandas_answer = None
            if destination == "HYBRID":
                yield _sse("status", stage="calculando")
                t0 = time.perf_counter()
                pandas_res = run_tabular_query(question, history, escopo)
                etapas.append(_etapa("calculando", t0))
                logs = pandas_res["logs"]
                pandas_answer = pandas_res["answer"]

            prompt = montar_prompt_sintese(destination, question, history, rec.docs, pandas_answer,
                                           ref=ref, escopo=escopo, versoes=rec.versoes)

            yield _sse("status", stage="gerando", fontes=len(prompt.sources))
            t0 = time.perf_counter()
            # Diferencial #3: a síntese parte do zero, como na reexecução (ver
            # `isolar_sintese`), senão o mesmo prompt pode render outro parecer.
            isolar_sintese()
            rascunho = Rascunho()
            cortada = False
            metadados: dict = {}
            mensagens = _mensagens(prompt.system_content, question, history)
            for pedaco in llm.stream(mensagens, format=SCHEMA_PARECER):
                conteudo = getattr(pedaco, "content", "")
                texto = conteudo if isinstance(conteudo, str) else ""
                novo = rascunho.alimentar(texto) if texto else ""
                if novo:
                    yield _sse("token", text=novo)
                cortada = cortada or _foi_cortada(pedaco)
                meta = getattr(pedaco, "response_metadata", None) or {}
                metadados.update({k: meta[k] for k in ("prompt_eval_count", "eval_count", "done_reason") if k in meta})
            res: ResultadoSintese = finalizar_sintese(
                rascunho.bruto, cortada, prompt.contexto, prompt.refs, _aviso_corte(), metadados,
                pergunta=question, vigencia=prompt.vigencia, normas=prompt.normas,
            )
            etapas.append(_etapa("gerando", t0, {"janela": prompt.janela, "modelo": metadados}))
            res.markdown = _com_aviso_de_falha(res.markdown, res.parecer, falha_analise, res.cortada)

            query_id = _registrar_dossie(
                question=question, history=history, destination=destination,
                reasoning=reasoning, resposta=res.markdown,
                etapas=etapas, inicio_total=inicio_total, search_query=search_query,
                docs=prompt.docs, sources=prompt.sources, system_content=prompt.system_content,
                cortada=res.cortada, resposta_bruta=res.bruto, parecer=res.parecer, escopo=escopo,
            )
            yield _sse(
                "done", sources=[s.model_dump() for s in prompt.sources], logs=logs, query_id=query_id,
                answer=res.markdown, parecer=res.parecer.model_dump() if res.parecer else None,
            )
        except Exception as e:
            # Erro DEPOIS do cabecalho HTTP 200 nao pode virar status code: vira
            # evento de erro, e a tela mostra em vez de ficar esperando para sempre.
            print(f"[chat/stream] Falha: {e}")
            yield _sse("error", detail=str(e))

    return StreamingResponse(
        eventos(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --- Rotas de Reprodutibilidade e Pista de Auditoria (Diferencial #3) ---

class ReexecucaoRequest(BaseModel):
    modo: Literal["mesmo_contexto", "acervo_atual"] = "mesmo_contexto"


@router.get("/reproducibility")
def listar_registros_reprodutibilidade(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Lista o histórico de consultas gravadas. `total` é o de TODO o histórico, não o da página."""
    return {
        "total": contar_dossies(),
        "limit": limit,
        "offset": offset,
        "items": listar_dossies(limite=limit, offset=offset),
    }


@router.get("/reproducibility/{query_id}")
def obter_registro_reprodutibilidade(query_id: str):
    """
    Dossiê probatório completo de uma consulta. `integridade_ok` diz se o conteúdo
    ainda confere com o selo SHA-256 gravado: `false` = adulterado ou de formato
    anterior ao selo completo.
    """
    dossie = obter_dossie(query_id)
    if not dossie:
        raise HTTPException(status_code=404, detail=f"Dossiê '{query_id}' não encontrado.")
    return {**dossie.model_dump(), "integridade_ok": verificar_integridade(dossie)}


@router.post("/reproducibility/{query_id}/reexecute")
def reexecutar_registro(query_id: str, request: Optional[ReexecucaoRequest] = None):
    """
    Reexecuta uma consulta registrada e compara os resultados.
    - 'mesmo_contexto': reenvia ao modelo o prompt EXATO gravado (afere o determinismo do modelo).
    - 'acervo_atual': refaz a busca no acervo de hoje (detecta se uma mudança no acervo alterou a base da resposta).
    """
    modo = request.modo if request else "mesmo_contexto"
    try:
        return reexecutar_consulta(query_id, modo=modo)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except DossieAdulterado as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ReexecucaoImpossivel as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Falha ao reexecutar consulta: {e}")


@router.get("/reproducibility/{query_id}/export")
def exportar_laudo_reprodutibilidade(query_id: str):
    """Exporta o dossiê da consulta formatado como laudo de auditoria em Markdown."""
    conteudo_md = exportar_dossie_markdown(query_id)
    if not conteudo_md:
        raise HTTPException(status_code=404, detail=f"Dossiê '{query_id}' não encontrado.")
    return PlainTextResponse(
        content=conteudo_md,
        media_type="text/markdown",
        headers={"Content-Disposition": f'inline; filename="dossie_{query_id}.md"'},
    )
