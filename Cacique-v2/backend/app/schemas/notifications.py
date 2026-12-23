from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class EquipoFavoritoNotificacion(BaseModel):
    """Referencia mínima al equipo favorito que origina una notificación."""

    id_equipo: int
    nombre: str
    escudo_url: str | None = None

    model_config = ConfigDict(from_attributes=True)


class NotificationItem(BaseModel):
    """Ítem agregado de notificación (partido o noticia) para un favorito."""

    id: str
    tipo: Literal["match", "news"]
    categoria: Literal["live", "upcoming", "finished", "news"]
    equipo_favorito: EquipoFavoritoNotificacion
    titulo: str
    subtitulo: str
    url_destino: str
    timestamp: datetime
    match_id: int | None = None
    news_id: str | None = None
    es_en_vivo: bool = False
    es_externo: bool = False
    imagen_url: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class NotificationsResponse(BaseModel):
    """Respuesta del endpoint agregador GET /api/notifications."""

    items: list[NotificationItem] = Field(default_factory=list)
    total: int
    live_count: int
    favoritos_count: int
    actualizado_en: datetime
