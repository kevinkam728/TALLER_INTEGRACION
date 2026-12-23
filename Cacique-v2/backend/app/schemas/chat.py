from typing import Optional, List
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    id_partido: Optional[int] = None
    history: List[dict] = Field(default_factory=list)


class ChatResponse(BaseModel):
    reply: str
    sources: List[str] = []
    used_llm: bool = False
    context: Optional[dict] = None