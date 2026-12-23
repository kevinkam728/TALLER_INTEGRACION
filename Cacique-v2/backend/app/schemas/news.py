from datetime import datetime

from pydantic import BaseModel, ConfigDict, HttpUrl
from pydantic.fields import PrivateAttr


class LigaDisponibleDTO(BaseModel):
    """Liga disponible para filtrar noticias (slug + nombre legible)."""

    slug: str
    nombre: str

    model_config = ConfigDict(from_attributes=True)


class NewsItemDTO(BaseModel):
    """Noticia normalizada (ESPN -> Dominio), sin tablas nuevas en BD."""

    id: str
    titulo: str
    resumen: str | None = None
    imagen_url: str | None = None
    url: HttpUrl
    fuente: str = "ESPN"
    liga_slug: str
    liga_nombre: str
    fecha_publicacion: datetime  # ISO UTC
    idioma: str | None = None

    # Campos internos de deduplicación (no se serializan en la respuesta)
    _prioridad: int = PrivateAttr(default=1)
    _titulo_normalizado: str = PrivateAttr(default="")
    _url_canonica: str = PrivateAttr(default="")
    _imagen_canonica: str | None = PrivateAttr(default=None)

    model_config = ConfigDict(from_attributes=True)


class NewsListResponse(BaseModel):
    noticias: list[NewsItemDTO]
    total: int
    limit: int
    offset: int
    ligas_disponibles: list[LigaDisponibleDTO]
    actualizado_at: datetime  # ISO UTC
