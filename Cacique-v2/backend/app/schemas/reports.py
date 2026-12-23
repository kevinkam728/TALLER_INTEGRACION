from typing import List, Optional
from pydantic import BaseModel, ConfigDict


class OverviewReport(BaseModel):
    total_partidos: int
    partidos_en_vivo: int
    partidos_finalizados: int
    competiciones_activas: int
    total_equipos: int
    total_usuarios: int
    registros_historial: int


class EloRankingItem(BaseModel):
    posicion: int
    equipo_id: int
    equipo_nombre: str
    equipo_escudo: Optional[str]
    elo_rating: float
    puntos: int
    diferencia_gol: int


class EloRankingReport(BaseModel):
    ranking: List[EloRankingItem]
    total: int


class ProbabilityAccuracyItem(BaseModel):
    id_partido: int
    match_id: str
    local: str
    visitante: str
    resultado_real: str  # "local", "empate", "visitante"
    prob_local: float
    prob_empate: float
    prob_visitante: float
    acierto: bool
    brier_score: float


class ProbabilityAccuracyReport(BaseModel):
    total_partidos: int
    aciertos: int
    precision: float  # accuracy rate
    brier_score_promedio: float
    detalles: List[ProbabilityAccuracyItem]


class AuditLogItem(BaseModel):
    id_auditoria: int
    fecha: str
    servicio: str
    operacion: str
    estado: str
    latencia_ms: Optional[int]
    detalle: Optional[str]


class AuditLogsResponse(BaseModel):
    logs: List[AuditLogItem]
    total: int
    limit: int
    offset: int