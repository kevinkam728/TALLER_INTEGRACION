from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel


class MatchStatus(str, Enum):
    PROGRAMADO = "programado"
    EN_JUEGO = "en_juego"
    MEDIO_TIEMPO = "medio_tiempo"
    FINALIZADO = "finalizado"
    POSTERGADO = "postergado"
    CANCELADO = "cancelado"


class EventType(str, Enum):
    GOL = "gol"
    PENAL = "penal"
    EN_CONTRA = "en_contra"
    TARJETA_AMARILLA = "tarjeta_amarilla"
    TARJETA_ROJA = "tarjeta_roja"
    CAMBIO = "cambio"
    VAR = "var"


class TeamBasic(BaseModel):
    id_equipo: int
    espn_id: str
    nombre: str
    escudo_url: str | None = None
    pais: str

    class Config:
        from_attributes = True


class JuegaResponse(BaseModel):
    id_equipo: int
    tipo: str  # local | visitante
    equipo: TeamBasic

    class Config:
        from_attributes = True


class EventResponse(BaseModel):
    nro_evento: int
    espn_event_key: str
    tipo: str
    descripcion: str
    minuto: int
    origen: str
    fecha_registro: datetime

    class Config:
        from_attributes = True


class HistorialResponse(BaseModel):
    timestamp: datetime
    prob_local: float
    prob_visitante: float
    prob_empate: float

    class Config:
        from_attributes = True


class CompetitionBasic(BaseModel):
    id_competicion: int
    espn_slug: str
    nombre: str
    temporada: int
    pais: str
    logo_url: str | None = None

    class Config:
        from_attributes = True


class MatchProbabilityBasic(BaseModel):
    prob_local: float
    prob_empate: float
    prob_visitante: float

    class Config:
        from_attributes = True


class MatchBasicResponse(BaseModel):
    id_partido: int
    id_competicion: int
    espn_id: str
    hora_inicio: datetime
    estado: str
    resultado_local: int | None = None
    resultado_visitante: int | None = None
    minuto_juego: int | None = None
    arbitro: str | None = None
    jornada: str | None = None
    juega: list[JuegaResponse] = []
    competicion: CompetitionBasic | None = None
    probabilities: MatchProbabilityBasic | None = None

    class Config:
        from_attributes = True


# ============================================================
# DTOs de detalle completo de partido (estadísticas, alineaciones, contexto)
# ============================================================


class MatchStatisticDTO(BaseModel):
    """Una métrica comparativa local vs visitante."""

    nombre: str
    seccion: str | None = None
    valor_local: int | float | str | None = None
    valor_visitante: int | float | str | None = None
    # Formato de presentación: "numero" | "porcentaje"
    formato: str = "numero"
    # Valor ya formateado como string para mostrar en el frontend (incluye % si aplica)
    valor_local_display: str | None = None
    valor_visitante_display: str | None = None
    # Marcar el valor mayor en metricas positivas (para resaltar visualmente).
    # En metricas "negativas" (faltas, fueras de juego, tarjetas) se deja False.
    destacar_local: bool = False
    destacar_visita: bool = False

    class Config:
        from_attributes = True


class LineupPlayerDTO(BaseModel):
    """Jugador de una alineación."""

    dorsal: str | None = None
    nombre: str
    posicion: str | None = None
    es_titular: bool = False
    evento: str | None = None  # gol, tarjeta, cambio, etc. si la BD lo guarda

    class Config:
        from_attributes = True


class LineupDTO(BaseModel):
    """Alineación de un equipo: formación + titulares + suplentes."""

    esquema: str | None = None
    titulares: list[LineupPlayerDTO] = []
    suplentes: list[LineupPlayerDTO] = []

    class Config:
        from_attributes = True


class H2HItemDTO(BaseModel):
    """Enfrentamiento previo entre los dos equipos."""

    id_partido: int | None = None
    espn_id: str | None = None
    fecha_hora: datetime
    resultado_local: int | None = None
    resultado_visitante: int | None = None
    estado: str
    origen: str = "bd"  # "bd" | "espn"
    equipo_local: str | None = None
    equipo_visitante: str | None = None

    class Config:
        from_attributes = True


class MatchContextDTO(BaseModel):
    """Contexto real desde BD: posición, racha y H2H."""

    posicion_local: int | None = None
    posicion_visitante: int | None = None
    racha_local: str | None = None  # ej. "G-E-P-G-G"
    racha_visitante: str | None = None
    h2h: list[H2HItemDTO] = []

    class Config:
        from_attributes = True


class MatchDetailResponse(MatchBasicResponse):
    eventos: list[EventResponse] = []
    detalles_avanzados: dict[str, Any] | None = None
    historial: HistorialResponse | None = None
    estadisticas: list[MatchStatisticDTO] = []
    alineaciones: dict[str, LineupDTO] = {}
    contexto: MatchContextDTO | None = None

    class Config:
        from_attributes = True


class MatchListResponse(BaseModel):
    partidos: list[MatchBasicResponse]
    total: int
    limit: int
    offset: int


class EnrichRequest(BaseModel):
    force: bool = False


class EnrichResponse(BaseModel):
    cached: bool
    eventos_nuevos: int | None = None
    tiene_estadisticas: bool | None = None
    tiene_formaciones: bool | None = None
    message: str | None = None
