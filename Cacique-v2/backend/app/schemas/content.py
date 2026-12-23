from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, Field


class ContentBase(BaseModel):
    titulo: str = Field(..., min_length=1, max_length=200)
    contenido: str = Field(..., min_length=1)


class ContentCreate(ContentBase):
    equipo_ids: List[int] = Field(default_factory=list)


class ContentUpdate(BaseModel):
    titulo: Optional[str] = Field(None, min_length=1, max_length=200)
    contenido: Optional[str] = Field(None, min_length=1)
    equipo_ids: Optional[List[int]] = None


class ContentResponse(BaseModel):
    id_noticia: int
    titulo: str
    contenido: str
    fecha: datetime
    external_url: Optional[str] = None
    equipos: List[dict] = []

    model_config = ConfigDict(from_attributes=True)


class ContentListResponse(BaseModel):
    contenidos: List[ContentResponse]
    total: int
    limit: int
    offset: int