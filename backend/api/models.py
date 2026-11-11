from pydantic import BaseModel
from typing import Any, Dict, List, Optional, Literal, Union

class ChatMessage(BaseModel):
    role: Literal["user", "ai"]
    content: str

class ChatRequest(BaseModel):
    question: str
    history: Optional[List[ChatMessage]] = None
    # REC-9: os documentos da auditoria (nomes de arquivo, como foram importados).
    # A consulta só usa estes. None = o índice inteiro, o comportamento anterior,
    # mantido para clientes antigos e para as ferramentas de medição; lista vazia
    # = a auditoria não tem documento, e o sistema se abstém sem buscar.
    documentos: Optional[List[str]] = None

class SourceItem(BaseModel):
    content: str
    filename: str
    page: Union[int, str, None] = None

class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceItem]
    logs: Optional[List[str]] = None
    query_id: Optional[str] = None
    # PRM-3: o parecer estruturado e conferido (`ai_engine.parecer.ParecerVerificado`).
    # None na rota TABULAR (o agente Pandas não produz parecer estruturado).
    parecer: Optional[Dict[str, Any]] = None

