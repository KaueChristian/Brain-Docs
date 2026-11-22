from datetime import date

from pydantic import BaseModel, field_validator
from typing import Any, Dict, List, Optional, Literal, Union

class ChatMessage(BaseModel):
    role: Literal["user", "ai"]
    content: str

class ChatRequest(BaseModel):
    question: str
    history: Optional[List[ChatMessage]] = None
    # Diferencial #2: a data da transação auditada (AAAA-MM-DD), contra a qual a
    # vigência dos documentos é conferida. Sem ela, vale a data que a PERGUNTA
    # ancora ("em 10/05/2019") e, na falta de ambas, hoje.
    data_referencia: Optional[str] = None

    @field_validator("data_referencia")
    @classmethod
    def _data_valida(cls, valor: Optional[str]) -> Optional[str]:
        if valor in (None, ""):
            return None
        try:
            date.fromisoformat(valor)
        except ValueError:
            raise ValueError("data_referencia deve ser uma data válida no formato AAAA-MM-DD")
        return valor
    # REC-9: os documentos da auditoria (nomes de arquivo, como foram importados).
    # A consulta só usa estes. None = o índice inteiro, o comportamento anterior,
    # mantido para clientes antigos e para as ferramentas de medição; lista vazia
    # = a auditoria não tem documento, e o sistema se abstém sem buscar.
    documentos: Optional[List[str]] = None
    # Diferenciais #4 e #5: o papel que o auditor escolheu para um documento da
    # auditoria ("referencia" = a regra; "examinado" = o que se confere). O que
    # não vier aqui tem o papel padrão (`data_processing/papeis.py`).
    papeis: Optional[Dict[str, Literal["referencia", "examinado"]]] = None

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

