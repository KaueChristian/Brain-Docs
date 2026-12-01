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
    # GOV-4 (Etapa 7): perfil RBAC ativo na consulta. None = sem restrição extra
    # (mantém compatibilidade com clientes legados e ferramentas de medição).
    perfil_acesso: Optional[Literal["leitor", "auditor_junior", "auditor_senior", "administrador"]] = None


class ClassificacaoDocumentoRequest(BaseModel):
    filename: str
    nivel_acesso: Literal["publico", "interno", "confidencial", "restrito"]


class ErasureRequest(BaseModel):
    filenames: Optional[List[str]] = None
    doc_ids: Optional[List[str]] = None
    motivo: str = ""
    incluir_dossies: bool = True


class AnonimizacaoPreviewRequest(BaseModel):
    texto: str


class RuntimeSettingsUpdateRequest(BaseModel):
    llm_model: Optional[str] = None
    num_ctx: Optional[int] = None
    num_predict: Optional[int] = None
    relevance_min_score: Optional[float] = None
    lgpd_anonymization_enabled: Optional[bool] = None
    rbac_default_level: Optional[Literal["publico", "interno", "confidencial", "restrito"]] = None
    ocr_deskew: Optional[bool] = None
    ocr_denoise: Optional[bool] = None
    ocr_binarize: Optional[bool] = None
    area_atuacao: Optional[
        Literal[
            "geral",
            "contabil_financeira",
            "licitacoes_contratos",
            "compliance_lgpd",
            "juridico_regulatorio",
            "controladoria_interna",
        ]
    ] = None
    estilo_parecer: Optional[Literal["padrao", "executivo", "detalhado"]] = None
    foco_profissional: Optional[str] = None
    instrucoes_adicionais: Optional[str] = None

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

