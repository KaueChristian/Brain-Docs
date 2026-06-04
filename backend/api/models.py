from pydantic import BaseModel
from typing import List, Optional, Literal, Union

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class ChatRequest(BaseModel):
    question: str
    history: Optional[List[ChatMessage]] = None

class SourceItem(BaseModel):
    content: str
    filename: str
    page: Union[int, str, None] = None

class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceItem]
    logs: Optional[List[str]] = None

