from datetime import datetime

from pydantic import BaseModel


class StandingResponse(BaseModel):
    id_posicion: int
    id_competicion: int
    id_equipo: int
    temporada: int
    grupo: str
    posicion: int
    puntos: int
    jugados: int
    ganados: int
    empatados: int
    perdidos: int
    goles_favor: int
    goles_contra: int
    diferencia_gol: int
    forma: str | None = None
    updated_at: datetime

    # Datos del equipo (se cargan en el service)
    equipo_nombre: str | None = None
    equipo_escudo: str | None = None

    class Config:
        from_attributes = True


class StandingListResponse(BaseModel):
    posiciones: list[StandingResponse]
    competicion_id: int
    temporada: int
    grupos: list[str]