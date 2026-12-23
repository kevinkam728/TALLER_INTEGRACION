
from pydantic import BaseModel


class SyncRequest(BaseModel):
    season_year: int | None = None


class SyncResponse(BaseModel):
    competiciones: int = 0
    equipos: int = 0
    partidos: int = 0
    posiciones: int = 0
    partidos_procesados: int = 0
    partidos_actualizados: int = 0
    partidos_enriquecidos: int = 0
    probabilidades_calculadas: int = 0
    errores: list[str] = []
    cached: bool | None = None
    message: str | None = None
    mensaje: str | None = None
    competiciones_actualizadas: int = 0
    duracion_ms: int = 0