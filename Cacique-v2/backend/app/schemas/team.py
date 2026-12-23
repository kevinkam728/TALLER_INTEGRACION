from pydantic import BaseModel, ConfigDict, Field


class TeamBasic(BaseModel):
    id_equipo: int
    espn_id: str
    nombre: str
    escudo_url: str | None = None
    pais: str
    estadio: str | None = None
    director_tecnico: str | None = None

    model_config = ConfigDict(from_attributes=True)


class TeamDetail(TeamBasic):
    elo_rating: float | None = None
    ultimos_partidos: list[dict] = []
    proximos_partidos: list[dict] = []
    plantel: list[dict] = []

    model_config = ConfigDict(from_attributes=True)


class PosicionActualDTO(BaseModel):
    """Posición del equipo en la tabla (read-only, desde BD)."""

    posicion: int | None = None
    competicion: str | None = None
    pj: int | None = None
    g: int | None = None
    e: int | None = None
    p: int | None = None
    gf: int | None = None
    gc: int | None = None
    dg: int | None = None
    pts: int | None = None


class PartidoOverviewDTO(BaseModel):
    """Partido resumido para overview de equipo (read-only, desde BD)."""

    id_partido: int
    fecha_hora: str | None = None
    competicion: str | None = None
    rival_nombre: str | None = None
    rival_escudo_url: str | None = None
    es_local: bool
    estado: str
    goles_equipo: int | None = None
    goles_rival: int | None = None
    resultado: str | None = None


class NoticiaOverviewDTO(BaseModel):
    """Noticia de equipo (read-only, desde BD)."""

    id_noticia: int
    titulo: str
    contenido: str
    fecha: str | None = None
    external_url: str | None = None


class TeamOverview(TeamBasic):
    """Vista de lectura (GET) de un equipo para 'Mis Equipos'.

    Todos los campos son read-only y provienen de BD real (no ESPN).
    """

    posicion_actual: PosicionActualDTO | None = None
    elo_rating: float | None = None
    proximos_partidos: list[PartidoOverviewDTO] = []
    ultimos_resultados: list[PartidoOverviewDTO] = []
    noticias: list[NoticiaOverviewDTO] = []
    jugadores: list[dict] = []
    tiene_jugadores: bool = False


class TipoAlertaUpdate(BaseModel):
    """PATCH para actualizar tipo_alerta de una suscripción favorita."""

    tipo_alerta: str = Field(
        description="Valor permitido: gol, tarjeta, inicio, final, todos, none"
    )


class TelegramLinkUpdate(BaseModel):
    """PATCH para guardar o desvincular chat_id_telegram del usuario."""

    chat_id_telegram: str | None = Field(
        default=None,
        description="ID de chat de Telegram. Si es null/ vacío, se desvincula.",
    )


class TelegramStatusDTO(BaseModel):
    """Estado real de Telegram (sin envío de mensajes)."""

    bot_configurado: bool
    vinculado: bool
    chat_id_telegram: str | None = None


class TelegramLinkResponse(BaseModel):
    """Respuesta de generación de enlace de vinculación."""

    deep_link: str
    bot_username: str
    expires_at: str


class TelegramVerifyResponse(BaseModel):
    """Respuesta de verificación de vinculación."""

    vinculado: bool
    chat_id_telegram: str | None = None
    mensaje: str


class TelegramTestResponse(BaseModel):
    """Respuesta de envío de notificación de prueba."""

    enviado: bool
    chat_id_telegram: str | None = None
    mensaje: str


class TelegramUnlinkResponse(BaseModel):
    """Respuesta de desvinculación de cuenta."""

    vinculado: bool
    chat_id_telegram: str | None = None
    mensaje: str


class TeamListResponse(BaseModel):
    equipos: list[TeamBasic]
    total: int
    limit: int
    offset: int


class PlayerBasic(BaseModel):
    id_jugador: int
    espn_id: str | None = None
    nombre: str
    posicion: str | None = None
    nacionalidad: str | None = None

    model_config = ConfigDict(from_attributes=True)


class PlayerListResponse(BaseModel):
    jugadores: list[PlayerBasic]
    total: int
