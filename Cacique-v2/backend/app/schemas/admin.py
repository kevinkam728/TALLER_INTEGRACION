from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UsuarioAdminDTO(BaseModel):
    id_usuario: int
    correo: str
    nombre_usuario: str
    es_admin: bool
    activo: bool
    fecha_registro: datetime | None = None
    telegram_vinculado: bool

    model_config = ConfigDict(from_attributes=True)


class UsuarioListResponse(BaseModel):
    usuarios: list[UsuarioAdminDTO]
    total: int
    limit: int
    offset: int


class UsuarioUpdateDTO(BaseModel):
    es_admin: bool | None = None
    activo: bool | None = None


class UsuarioMessage(BaseModel):
    mensaje: str
    user_id: int | None = None


class BackupFileInfo(BaseModel):
    nombre: str
    fecha: str
    tamano_bytes: int


class BackupListResponse(BaseModel):
    backups: list[BackupFileInfo]
    total: int
    limit: int
    offset: int


class BackupCreateResponse(BaseModel):
    mensaje: str
    archivo: str
    tamano_bytes: int
    checksum_sha256: str | None = None


class KPIResponse(BaseModel):
    usuarios_totales: int
    usuarios_activos: int
    usuarios_admins: int
    partidos_hoy: int
    partidos_en_juego: int
    partidos_medio_tiempo: int
    partidos_programado: int
    partidos_finalizado: int
    eventos_recientes_24h: int
    ultimo_backup: BackupFileInfo | None = None


class SubsystemStatus(BaseModel):
    nombre: str
    disponible: bool
    detalle: str
    jobs: list[dict] = []


class SystemStatusResponse(BaseModel):
    subsistemas: list[SubsystemStatus]
    partidos_por_estado: dict
    backlog_enriquecimiento: int
    suscripciones_telegram: int
    flags_config: dict


class ReporteModeracionDTO(BaseModel):
    id_reporte: int
    id_usuario: int | None = None
    tipo: str
    referencia: str | None = None
    descripcion: str
    estado: str
    nota_admin: str | None = None
    creado_at: datetime
    resuelto_at: datetime | None = None
    resuelto_por: int | None = None
    # Nombre de usuario del reportante (solo informativo para la tabla de moderacion).
    nombre_usuario: str | None = None

    model_config = ConfigDict(from_attributes=True)


class ReporteMeDTO(BaseModel):
    """Schema de respuesta para GET /api/reports/me (propios reportes).

    No expone nota_admin ni resuelto_por (campos exclusivos de admin).
    """

    id_reporte: int
    tipo: str
    referencia: str | None = None
    descripcion: str
    estado: str
    creado_at: datetime
    resuelto_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class ReporteListResponse(BaseModel):
    reportes: list[ReporteModeracionDTO]
    total: int
    conteo_por_estado: dict
    limit: int
    offset: int


class ReporteUpdateDTO(BaseModel):
    estado: str = Field(..., min_length=1, max_length=30)
    nota_admin: str | None = None


class ReporteCreateDTO(BaseModel):
    tipo: str = Field(..., min_length=1, max_length=30)
    referencia: str | None = None
    descripcion: str = Field(..., min_length=1, max_length=4000)


class SimuladorListResponse(BaseModel):
    simulaciones: list[dict]
    total: int


class SyncPendingResponse(BaseModel):
    mensaje: str
    partido_procesados: int
    candidatos: int = 0
    enriquecidos: int = 0
    errores: list[str] = []


__all__ = [
    "UsuarioAdminDTO",
    "UsuarioListResponse",
    "UsuarioUpdateDTO",
    "UsuarioMessage",
    "BackupFileInfo",
    "BackupListResponse",
    "BackupCreateResponse",
    "KPIResponse",
    "SubsystemStatus",
    "SystemStatusResponse",
    "ReporteModeracionDTO",
    "ReporteListResponse",
    "ReporteUpdateDTO",
    "ReporteCreateDTO",
    "ReporteMeDTO",
    "SimuladorListResponse",
    "SyncPendingResponse",
]
