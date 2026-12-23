from pydantic import BaseModel, ConfigDict, Field


class FavoriteTeamAdd(BaseModel):
    tipo_alerta: str = Field(
        default="todos",
        description="Tipo de alerta: todos, goles, tarjetas, inicio, fin",
    )
    chat_id_telegram: str | None = None


class FavoriteTeamResponse(BaseModel):
    id_equipo: int
    nombre: str
    escudo_url: str | None = None
    pais: str
    estadio: str | None = None
    tipo_alerta: str
    chat_id_telegram: str | None = None

    model_config = ConfigDict(from_attributes=True)


class FavoritesResponse(BaseModel):
    equipos: list[FavoriteTeamResponse] = []
    total: int
