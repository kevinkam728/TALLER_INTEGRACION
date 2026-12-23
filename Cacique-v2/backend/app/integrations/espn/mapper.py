import re
import unicodedata
from datetime import datetime
from typing import Any

from pydantic import BaseModel, field_validator

MIN_COMPETIDORES_H2H = 2  # un partido H2H tiene exactamente 2 competidores

# ============================================================
# DTOs Pydantic para respuestas de ESPN (tipado estricto)
# ============================================================


class ESPNCompetitionDTO(BaseModel):
    id: str
    slug: str
    name: str
    season: dict[str, Any] | None = None
    country: str | None = None
    logo: str | None = None

    @field_validator("season", mode="before")
    @classmethod
    def parse_season(cls, v):
        if isinstance(v, dict):
            return v
        return {}


class ESPNTeamDTO(BaseModel):
    id: str
    name: str
    displayName: str | None = None
    shortDisplayName: str | None = None
    abbreviation: str | None = None
    logo: str | None = None
    logos: list[dict[str, Any]] | None = None
    location: str | None = None
    color: str | None = None
    record: list[dict] | None = None


class TeamSyncDTO(BaseModel):
    """Equipo normalizado listo para upsert en BD."""

    espn_id: str
    nombre: str
    escudo_url: str | None = None
    pais: str = "Desconocido"


class CompetitionSyncDTO(BaseModel):
    """Competición normalizada lista para upsert en BD."""

    espn_slug: str
    nombre: str
    pais: str
    logo_url: str | None = None
    temporada: int
    tipo: str = "liga"
    cantidad_fechas: int | None = None
    existen_vueltas: bool = False


class DayMatchDTO(BaseModel):
    """Partido del día normalizado listo para upsert en BD."""

    espn_id: str
    local: TeamSyncDTO
    visitante: TeamSyncDTO
    hora_inicio: datetime
    estado: str
    resultado_local: int | None = None
    resultado_visitante: int | None = None
    minuto_juego: int | None = None
    arbitro: str | None = None
    jornada: str | None = None
    temporada: int


class ScoreboardDTO(BaseModel):
    """Scoreboard de ESPN normalizado (competición + partidos)."""

    competicion: CompetitionSyncDTO
    partidos: list[DayMatchDTO] = []


class ESPNPlayerDTO(BaseModel):
    id: str
    name: str
    displayName: str | None = None
    shortName: str | None = None
    position: str | None = None
    jersey: str | None = None
    nationality: str | None = None
    statistics: dict | None = None


class ESPNMatchDTO(BaseModel):
    id: str
    name: str
    shortName: str | None = None
    date: str
    status: dict[str, Any]
    competitions: list[dict[str, Any]]
    season: dict[str, Any] | None = None


class ESPNEventDTO(BaseModel):
    id: str
    type: dict[str, Any]
    text: str
    clock: dict[str, Any] | None = None
    competition: dict[str, Any] | None = None


class ESPNStandingDTO(BaseModel):
    name: str
    displayName: str | None = None
    abbreviation: str | None = None
    stats: list[dict[str, Any]] | None = None
    team: dict[str, Any] | None = None


class StandingEntryDTO(BaseModel):
    """Equipo en una tabla de posiciones normalizado (ESPN -> Dominio)."""

    espn_team_id: str
    nombre: str | None = None
    escudo_url: str | None = None
    grupo: str = "General"
    posicion: int
    pj: int = 0
    pg: int = 0
    pe: int = 0
    pp: int = 0
    gf: int = 0
    gc: int = 0
    dif: int = 0
    puntos: int = 0
    forma: str | None = None


class StandingsDTO(BaseModel):
    """Tabla de posiciones normalizada de una competición."""

    slug: str | None = None
    nombre: str | None = None
    equipos: list[StandingEntryDTO] = []


class H2HCompetitorDTO(BaseModel):
    """Competidor de un partido H2H de ESPN (seasonseries)."""

    home_away: str  # "home" | "away"
    team_id: str
    team_name: str | None = None
    team_short: str | None = None
    logo: str | None = None
    score: int | None = None


class H2HEventDTO(BaseModel):
    """Partido previo (head-to-head) de ESPN seasonseries."""

    espn_id: str
    date: str | None = None
    estado: str | None = None  # raw ESPN status (ej. "post", STATUS_FULL_TIME)
    completado: bool = False
    competitors: list[H2HCompetitorDTO] = []


class H2HSeriesDTO(BaseModel):
    """Serie head-to-head completa de ESPN (seasonseries[0])."""

    type: str | None = None
    title: str | None = None
    summary: str | None = None
    series_label: str | None = None
    series_score: str | None = None
    short_summary: str | None = None
    total_competitions: int | None = None
    events: list[H2HEventDTO] = []


class ESPNSummaryDTO(BaseModel):
    header: dict[str, Any] | None = None
    boxscore: dict[str, Any] | None = None
    plays: dict[str, Any] | None = None
    keyEvents: list[dict[str, Any]] | None = None
    rosters: list[dict[str, Any]] | None = None
    officials: list[dict[str, Any]] | None = None
    seasonseries: list[dict[str, Any]] | None = None

    @field_validator("keyEvents", "rosters", "officials", "seasonseries", mode="before")
    @classmethod
    def _coerce_dict_lists(cls, value: Any) -> list[dict[str, Any]] | None:
        """Tolera listas ausentes/no-dict (ESPN a veces envía nulos o strings)."""
        if not isinstance(value, list):
            return None
        return [item for item in value if isinstance(item, dict)]


# ============================================================
# Catálogo oficial de competiciones
# ============================================================

# URL oficial de ESPN CDN para escudos de competiciones de soccer.
# Formato: https://a.espncdn.com/i/leaguelogos/soccer/500/{espn_league_id}.png
ESPN_LEAGUE_LOGO_CDN: dict[str, str | None] = {
    "eng.1": "https://a.espncdn.com/i/leaguelogos/soccer/500/23.png",  # Premier League
    "esp.1": "https://a.espncdn.com/i/leaguelogos/soccer/500/15.png",  # LaLiga
    "ita.1": "https://a.espncdn.com/i/leaguelogos/soccer/500/12.png",  # Serie A
    "ger.1": "https://a.espncdn.com/i/leaguelogos/soccer/500/10.png",  # Bundesliga
    "fra.1": "https://a.espncdn.com/i/leaguelogos/soccer/500/9.png",  # Ligue 1
    "arg.1": "https://a.espncdn.com/i/leaguelogos/soccer/500/1.png",  # Liga Profesional Argentina
    "bra.1": "https://a.espncdn.com/i/leaguelogos/soccer/500/85.png",  # Brasileirão Serie A
    # UEFA Champions League
    "uefa.champions": "https://a.espncdn.com/i/leaguelogos/soccer/500/2.png",
    # UEFA Europa League
    "uefa.europa": "https://a.espncdn.com/i/leaguelogos/soccer/500/2310.png",
    "uefa.europa.conf": None,  # Conferencia: logo vía fetch_league_metadata
    # Copa Libertadores
    "conmebol.libertadores": "https://a.espncdn.com/i/leaguelogos/soccer/500/13.png",
    # Copa Sudamericana
    "conmebol.sudamericana": "https://a.espncdn.com/i/leaguelogos/soccer/500/493.png",
    # arg.copa: None -> se toma directamente el logos[0].href de fetch_league_metadata("arg.copa")
    "arg.copa": None,
}

COMPETITIONS_CATALOG: dict[str, dict[str, Any]] = {
    "eng.1": {
        "nombre": "Premier League",
        "pais": "Inglaterra",
        "tipo": "liga",
        "cantidad_fechas": 38,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["eng.1"],
    },
    "esp.1": {
        "nombre": "LaLiga",
        "pais": "España",
        "tipo": "liga",
        "cantidad_fechas": 38,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["esp.1"],
    },
    "ita.1": {
        "nombre": "Serie A",
        "pais": "Italia",
        "tipo": "liga",
        "cantidad_fechas": 38,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["ita.1"],
    },
    "ger.1": {
        "nombre": "Bundesliga",
        "pais": "Alemania",
        "tipo": "liga",
        "cantidad_fechas": 34,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["ger.1"],
    },
    "fra.1": {
        "nombre": "Ligue 1",
        "pais": "Francia",
        "tipo": "liga",
        "cantidad_fechas": 34,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["fra.1"],
    },
    "arg.1": {
        "nombre": "Liga Profesional Argentina",
        "pais": "Argentina",
        "tipo": "liga",
        "cantidad_fechas": 27,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["arg.1"],
    },
    "arg.copa": {
        "nombre": "Copa Argentina",
        "pais": "Argentina",
        "tipo": "copa",
        "existen_vueltas": False,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["arg.copa"],
    },
    "conmebol.libertadores": {
        "nombre": "Copa Libertadores",
        "pais": "Sudamérica",
        "tipo": "copa",
        "existen_vueltas": True,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["conmebol.libertadores"],
    },
    "conmebol.sudamericana": {
        "nombre": "Copa Sudamericana",
        "pais": "Sudamérica",
        "tipo": "copa",
        "existen_vueltas": True,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["conmebol.sudamericana"],
    },
    "uefa.champions": {
        "nombre": "UEFA Champions League",
        "pais": "Europa",
        "tipo": "copa",
        "existen_vueltas": True,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["uefa.champions"],
    },
    "uefa.europa": {
        "nombre": "UEFA Europa League",
        "pais": "Europa",
        "tipo": "copa",
        "existen_vueltas": True,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["uefa.europa"],
    },
    "uefa.europa.conf": {
        "nombre": "UEFA Conference League",
        "pais": "Europa",
        "tipo": "copa",
        "existen_vueltas": True,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["uefa.europa.conf"],
    },
    "bra.1": {
        "nombre": "Brasileirão Serie A",
        "pais": "Brasil",
        "tipo": "liga",
        "cantidad_fechas": 38,
        "logo_espn_cdn": ESPN_LEAGUE_LOGO_CDN["bra.1"],
    },
}


# ============================================================
# Mapeo de estados ESPN -> Dominio
# ============================================================

STATUS_MAP: dict[str, str] = {
    "STATUS_SCHEDULED": "programado",
    "STATUS_IN_PROGRESS": "en_juego",
    "STATUS_FIRST_HALF": "en_juego",
    "STATUS_SECOND_HALF": "en_juego",
    "STATUS_OVERTIME": "en_juego",
    "STATUS_HALFTIME": "medio_tiempo",
    "STATUS_FINAL": "finalizado",
    "STATUS_FULL_TIME": "finalizado",
    "STATUS_POSTPONED": "postergado",
    "STATUS_CANCELED": "cancelado",
    # Valores genéricos de `status.type.state` usados por ESPN en scoreboards reales
    "pre": "programado",
    "in": "en_juego",
    "post": "finalizado",
    "final": "finalizado",
}


def normalize_status(espn_status: dict[str, Any] | str) -> str:
    """Normaliza estado de ESPN a dominio."""
    if isinstance(espn_status, str):
        return STATUS_MAP.get(espn_status, "programado")

    if not isinstance(espn_status, dict):
        return "programado"

    status_type = espn_status.get("type", {}) or {}
    # `type.name` es más específico que `type.state` (ej: STATUS_POSTPONED vs post)
    for key in ("name", "state"):
        value = status_type.get(key)
        if isinstance(value, str) and value in STATUS_MAP:
            return STATUS_MAP[value]

    fallback = (
        status_type.get("state") or status_type.get("name") or status_type.get("description", "")
    )
    return STATUS_MAP.get(fallback, "programado")


def normalize_minute(  # noqa: PLR0911 - múltiples formatos de reloj ESPN
    espn_clock: dict[str, Any] | None, status_state: str | None = None
) -> int | None:
    """Normaliza minuto de juego de ESPN a entero (minutos)."""
    if not espn_clock:
        return None

    # Si el partido está programado, no hay minuto de juego
    if status_state == "STATUS_SCHEDULED":
        return None

    display_value = espn_clock.get("displayValue", "")
    if not display_value:
        return None

    # Caso: segundos (ej. "2700") - ESPN usa segundos en clock
    if display_value.isdigit():
        seconds = int(display_value)
        # Si es un valor grande (> 600), probablemente son segundos
        if seconds > 600:  # noqa: PLR2004 - umbral segundos vs minutos
            return seconds // 60
        # Valores pequeños (30, 45, 67) probablemente ya son minutos
        return seconds

    # Caso: formato "45+2'" o "90'"
    match = re.match(r"(\d+)", display_value)
    if match:
        return int(match.group(1))

    return None


def generate_event_key(minuto: int, tipo: str, origen: str, jugador: str | None) -> str:
    """Genera clave determinista para evento."""
    if jugador:
        # Normalizar unicode (quitar acentos)
        jugador_norm = (
            unicodedata.normalize("NFKD", jugador).encode("ascii", "ignore").decode("ascii")
        )
        jugador_norm = jugador_norm.lower().replace(" ", "_").replace(".", "")
        jugador_norm = re.sub(r"[^a-z0-9_]", "", jugador_norm)
    else:
        jugador_norm = "desconocido"
    return f"{minuto}_{tipo}_{origen}_{jugador_norm}"


# ============================================================
# Mappers principales
# ============================================================


def map_competition(raw: dict[str, Any], season_year: int) -> dict[str, Any]:
    """Mapea competición ESPN a dict para BD (tabla base competicion)."""
    catalog = COMPETITIONS_CATALOG.get(raw.get("slug", ""), {})
    return {
        "espn_slug": raw.get("slug"),
        "nombre": catalog.get("nombre") or raw.get("name"),
        "temporada": season_year,
        "pais": catalog.get("pais") or raw.get("country", "Desconocido"),
        "logo_url": raw.get("logo"),
    }


def extract_logo(raw: dict[str, Any] | None) -> str | None:
    """Extrae URL de logo desde `logo`, `logos[0].href` o `team.logo`."""
    if not isinstance(raw, dict):
        return None
    logo = raw.get("logo")
    if isinstance(logo, str) and logo:
        return logo
    logos = raw.get("logos")
    if isinstance(logos, list):
        for item in logos:
            if isinstance(item, dict) and item.get("href"):
                return str(item["href"])
    return None


def map_team(raw: dict[str, Any]) -> dict[str, Any]:
    """Mapea equipo ESPN a dict para BD."""
    team_data = raw.get("team", raw) if isinstance(raw, dict) else {}
    if not isinstance(team_data, dict):
        team_data = {}
    return {
        "espn_id": team_data.get("id"),
        "nombre": (
            team_data.get("displayName")
            or team_data.get("name")
            or team_data.get("shortDisplayName")
        ),
        "escudo_url": extract_logo(team_data),
        "pais": team_data.get("location") or "Desconocido",
        "estadio": None,  # ESPN no siempre trae estadio en scoreboard
        "director_tecnico": None,
    }


def map_player(raw: dict[str, Any], id_equipo: int) -> dict[str, Any]:
    """Mapea jugador ESPN a dict para BD."""
    player_data = raw.get("athlete", raw)
    return {
        "id_equipo": id_equipo,
        "espn_id": player_data.get("id"),
        "nombre": player_data.get("displayName") or player_data.get("name"),
        "posicion": player_data.get("position", {}).get("abbreviation")
        if isinstance(player_data.get("position"), dict)
        else player_data.get("position"),
        "nacionalidad": player_data.get("nationality"),
        "estadisticas_temporada": player_data.get("statistics"),
    }


def status_minute(status: dict[str, Any] | None) -> int | None:
    """Extrae minuto de juego desde el objeto status crudo de ESPN."""
    if not isinstance(status, dict) or normalize_status(status) == "programado":
        return None

    status_type = status.get("type", {}) or {}
    type_name = status_type.get("name") if isinstance(status_type, dict) else None

    display = status.get("displayClock")
    cleaned = display.strip() if isinstance(display, str) else ""
    if cleaned:
        upper = cleaned.upper()
        if upper in ("HT", "HALFTIME") and "HALF" in str(type_name or "").upper():
            return 45
        if upper in ("FT", "AET", "PEN"):
            return 90
        match = re.match(r"(\d+)", cleaned)
        if match:
            return int(match.group(1))

    clock = status.get("clock")
    minute = None
    if isinstance(clock, dict):
        minute = normalize_minute(clock, type_name)
    elif isinstance(clock, int | float) and clock > 0:
        minute = int(clock) // 60

    return minute


def _parse_score(value: Any) -> int | None:
    """Parsea marcador conservando el 0 real (no confundirlo con ausencia)."""
    if value is None:
        return None
    if isinstance(value, int | float):
        return int(value)
    text = str(value).strip()
    if text.isdigit():
        return int(text)
    return None


def _extract_referee(officials: list[Any] | None) -> str | None:
    if not isinstance(officials, list):
        return None
    for off in officials:
        if not isinstance(off, dict):
            continue
        off_type = off.get("type")
        if isinstance(off_type, dict):
            off_type = off_type.get("name") or off_type.get("id")
        if str(off_type or "").lower() == "referee":
            return off.get("displayName") or off.get("name")
    return None


def _extract_jornada(event: dict[str, Any], competition: dict[str, Any]) -> str | None:
    """Extrae la jornada/instancia de un evento de ESPN.

    Prioridad:
    1. `event.week.number` -> "Fecha {num}" (ligas regulares)
    2. `competition.round` (numero o displayName)
    3. `notes[0].headline` (fase eliminatoria/copa: "Octavos de Final", etc.)
    4. `season.type.name` (tipo de instancia)
    """
    # 1. Jornada de liga desde event.week
    week = event.get("week") if isinstance(event.get("week"), dict) else None
    if week:
        number = week.get("number")
        if number is not None:
            return f"Fecha {number}"

    # 2. Ronda desde competition.round
    round_info = competition.get("round") if isinstance(competition, dict) else None
    if isinstance(round_info, dict):
        number = round_info.get("number") or round_info.get("displayName")
        if number is not None:
            return str(number)
    elif round_info is not None:
        return str(round_info)

    # 3. Fase eliminatoria desde notes[0].headline
    notes = event.get("notes") if isinstance(event.get("notes"), list) else []
    if notes and isinstance(notes[0], dict):
        headline = notes[0].get("headline")
        if headline:
            return str(headline)

    # 4. Tipo de instancia desde season.type.name
    season = event.get("season") if isinstance(event.get("season"), dict) else {}
    season_type = season.get("type") if isinstance(season.get("type"), dict) else {}
    type_name = season_type.get("name") if isinstance(season_type, dict) else None
    if type_name:
        return str(type_name)

    return None


def map_match(raw: ESPNMatchDTO | dict[str, Any], competicion_id: int) -> dict[str, Any]:
    """Mapea partido ESPN a dict para BD."""

    # Handle both dict and Pydantic model
    def get_attr(obj, key, default=None):
        if hasattr(obj, key):
            return getattr(obj, key)
        return obj.get(key, default)

    competitions = get_attr(raw, "competitions", []) or []
    competition = competitions[0] if competitions else {}
    if not isinstance(competition, dict):
        competition = {}
    competitors = competition.get("competitors", []) or []

    # Determinar local/visitante
    local = next(
        (c for c in competitors if c.get("homeAway") == "home"),
        competitors[0] if competitors else {},
    )
    visitante = next(
        (c for c in competitors if c.get("homeAway") == "away"),
        competitors[1] if len(competitors) > 1 else {},
    )

    # Parsear fecha
    date_str = get_attr(raw, "date", "") or competition.get("date", "")
    dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))

    # Estado y minuto
    status = get_attr(raw, "status", {}) or {}
    estado = normalize_status(status)
    minuto = status_minute(status)

    # Resultado - solo parsear si no es programado (score puede venir como "0" en programados)
    resultado_local = None
    resultado_visitante = None
    if estado not in ("programado", "postergado", "cancelado"):
        resultado_local = _parse_score(local.get("score"))
        resultado_visitante = _parse_score(visitante.get("score"))

    jornada = _extract_jornada(raw if isinstance(raw, dict) else {}, competition)
    arbitro = _extract_referee(competition.get("officials"))

    return {
        "id_competicion": competicion_id,
        "espn_id": get_attr(raw, "id", ""),
        "hora_inicio": dt,
        "estado": estado,
        "resultado_local": resultado_local,
        "resultado_visitante": resultado_visitante,
        "minuto_juego": minuto,
        "arbitro": arbitro,
        "jornada": jornada,
        "detalles_avanzados": None,
        "enriquecido_at": None,
    }


MIN_TEAMS_PER_MATCH = 2


# Mapeo de nombres de estadísticas de ESPN (camelCase, ya normalizados a minúscula)
# → nombres de dominio (minúscula, snake_case). Se usa en map_summary para leer
# las métricas con la misma clave normalizada en minúscula.
ESPN_STAT_TO_DOMAIN: dict[str, str] = {
    "possessionpct": "posesion",
    "totalshots": "remates_totales",
    "shotsontarget": "remates_al_arco",
    "woncorners": "corners",
    "cornerkicks": "corners",
    "foulscommitted": "faltas",
    "fouls": "faltas",
    "offsides": "offsides",
    "yellowcards": "tarjetas_amarillas",
    "redcards": "tarjetas_rojas",
    "saves": "atajadas",
    "goalkeepersaves": "atajadas",
    "totalpasses": "pases",
    "accuratepasses": "pases_precisos",
    "passpct": "precision_pases",
}


def map_day_team(raw_team: dict[str, Any]) -> TeamSyncDTO | None:
    """Mapea equipo crudo de scoreboard a DTO tipado."""
    if not isinstance(raw_team, dict):
        return None
    espn_id = raw_team.get("id")
    nombre = raw_team.get("displayName") or raw_team.get("name") or raw_team.get("shortDisplayName")
    if not espn_id or not nombre:
        return None
    return TeamSyncDTO(
        espn_id=str(espn_id),
        nombre=str(nombre),
        escudo_url=extract_logo(raw_team),
        pais=str(raw_team.get("location") or "Desconocido"),
    )


def _parse_iso_datetime(value: Any) -> datetime | None:
    text = str(value or "")
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def _resolve_day_competitors(
    competitors: list[Any],
) -> tuple[dict[str, Any], dict[str, Any], TeamSyncDTO, TeamSyncDTO] | None:
    """Resuelve local/visitante + equipos DTO de una lista de competidores."""
    local_raw = next(
        (c for c in competitors if isinstance(c, dict) and c.get("homeAway") == "home"), None
    )
    away_raw = next(
        (c for c in competitors if isinstance(c, dict) and c.get("homeAway") == "away"), None
    )
    if local_raw is None:
        local_raw = competitors[0]
    if away_raw is None:
        away_candidates = [c for c in competitors if isinstance(c, dict) and c is not local_raw]
        away_raw = away_candidates[0] if away_candidates else None
    if not isinstance(local_raw, dict) or not isinstance(away_raw, dict) or local_raw is away_raw:
        return None
    local = map_day_team(local_raw.get("team") or {})
    visitante = map_day_team(away_raw.get("team") or {})
    if not local or not visitante:
        return None
    return local_raw, away_raw, local, visitante


def map_day_match(event: dict[str, Any], temporada: int) -> DayMatchDTO | None:
    """Mapea un evento de scoreboard diario a DayMatchDTO."""
    if not isinstance(event, dict):
        return None
    espn_id = event.get("id")
    competitions = event.get("competitions") or []
    if (
        not espn_id
        or not isinstance(competitions, list)
        or not competitions
        or not isinstance(competitions[0], dict)
    ):
        return None

    competition = competitions[0]
    competitors = competition.get("competitors") or []
    if not isinstance(competitors, list) or len(competitors) < MIN_TEAMS_PER_MATCH:
        return None

    resolved = _resolve_day_competitors(competitors)
    date_str = event.get("date") or competition.get("startDate") or competition.get("date")
    dt = _parse_iso_datetime(date_str)
    if resolved is None or dt is None:
        return None
    local_raw, away_raw, local, visitante = resolved

    status = event.get("status") or competition.get("status") or {}
    estado = normalize_status(status)
    resultado_local = None
    resultado_visitante = None
    if estado not in ("programado", "postergado", "cancelado"):
        resultado_local = _parse_score(local_raw.get("score"))
        resultado_visitante = _parse_score(away_raw.get("score"))

    event_season = event.get("season") if isinstance(event.get("season"), dict) else {}
    match_temporada = int(event_season.get("year") or temporada)

    return DayMatchDTO(
        espn_id=str(espn_id),
        local=local,
        visitante=visitante,
        hora_inicio=dt,
        estado=estado,
        resultado_local=resultado_local,
        resultado_visitante=resultado_visitante,
        minuto_juego=status_minute(status),
        arbitro=_extract_referee(competition.get("officials")),
        jornada=_extract_jornada(event, competition),
        temporada=match_temporada,
    )


def map_scoreboard(raw: dict[str, Any], slug: str, fallback_year: int) -> ScoreboardDTO:
    """Mapea respuesta raw de scoreboard a ScoreboardDTO."""
    if not isinstance(raw, dict):
        raw = {}
    leagues = raw.get("leagues") if isinstance(raw.get("leagues"), list) else []
    league = leagues[0] if leagues and isinstance(leagues[0], dict) else {}
    catalog = COMPETITIONS_CATALOG.get(slug, {})

    season = league.get("season") if isinstance(league.get("season"), dict) else {}
    temporada = int(season.get("year") or fallback_year)

    events = raw.get("events") if isinstance(raw.get("events"), list) else []
    if not season.get("year"):
        for event in events:
            if isinstance(event, dict):
                event_season = event.get("season")
                if isinstance(event_season, dict) and event_season.get("year"):
                    temporada = int(event_season["year"])
                    break

    competicion = CompetitionSyncDTO(
        espn_slug=slug,
        nombre=str(catalog.get("nombre") or league.get("name") or slug),
        pais=str(catalog.get("pais") or league.get("country") or "Desconocido"),
        logo_url=extract_logo(league),
        temporada=temporada,
        tipo=str(catalog.get("tipo") or "liga"),
        cantidad_fechas=catalog.get("cantidad_fechas"),
        existen_vueltas=bool(catalog.get("existen_vueltas", False)),
    )

    partidos: list[DayMatchDTO] = []
    for event in events:
        day_match = map_day_match(event, temporada)
        if day_match:
            partidos.append(day_match)

    return ScoreboardDTO(competicion=competicion, partidos=partidos)


def map_juega(
    competitors: list[dict], partido_id: int, equipo_map: dict[str, int]
) -> list[dict[str, Any]]:
    """Mapea relación juega (local/visitante)."""
    result = []
    for c in competitors:
        espn_team_id = c.get("team", {}).get("id") or c.get("id")
        tipo = "local" if c.get("homeAway") == "home" else "visitante"
        if espn_team_id in equipo_map:
            result.append(
                {
                    "id_equipo": equipo_map[espn_team_id],
                    "id_partido": partido_id,
                    "tipo": tipo,
                }
            )
    return result


def _normalizar_texto_evento(value: Any) -> str:
    """Normaliza texto (minúsculas, sin acentos, espacios simples) para matching."""
    texto = (
        unicodedata.normalize("NFKD", str(value or ""))
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    return re.sub(r"\s+", " ", texto.lower()).strip()


def _extraer_type_text(raw_type: Any) -> str:
    """Extrae texto de tipo ESPN tolerando dict, str o None."""
    if isinstance(raw_type, dict):
        return str(
            raw_type.get("text")
            or raw_type.get("type")
            or raw_type.get("name")
            or raw_type.get("description")
            or ""
        )
    return str(raw_type or "")


def _clasificar_tipo_evento(texto: str) -> str:  # noqa: PLR0911, PLR0912 - variantes ESPN
    """Clasifica un texto de tipo/descripción ESPN a tipo de dominio."""
    t = _normalizar_texto_evento(texto).replace("_", " ")
    if not t:
        return "otro"
    if "own goal" in t or "en contra" in t:
        return "en_contra"
    if (
        "penalty - missed" in t
        or "penalty missed" in t
        or "missed penalty" in t
        or "penal fallado" in t
        or "penalti fallado" in t
    ):
        return "penal_fallado"
    if (
        "second yellow" in t
        or "yellow red" in t
        or "yellow-red" in t
        or "doble amarilla" in t
        or "segunda amarilla" in t
    ):
        return "doble_amarilla"
    if "yellow card" in t or "tarjeta amarilla" in t or t == "amarilla":
        return "tarjeta_amarilla"
    if "red card" in t or "tarjeta roja" in t or t == "roja":
        return "tarjeta_roja"
    if "substitution" in t or "sustitucion" in t or "cambio" in t:
        return "cambio"
    if t == "var" or " var" in t or "var " in t or "video assistant" in t:
        return "var"
    if "kickoff" in t or "kick off" in t or "inicio" in t or "start of match" in t:
        return "inicio"
    if (
        "halftime" in t
        or "half time" in t
        or "half-time" in t
        or "entretiempo" in t
        or "medio tiempo" in t
        or "end of first half" in t
    ):
        return "entretiempo"
    if (
        "full time" in t
        or "full-time" in t
        or "fulltime" in t
        or "final del partido" in t
        or "end of match" in t
        or "match end" in t
        or "final whistle" in t
        or t == "final"
    ):
        return "final"
    if "penalty" in t or "penal" in t:
        return "penal"
    if "goal" in t or "gol" in t:
        return "gol"
    return "otro"


def _resolver_tipo_evento(type_text: str, descripcion: str) -> str:
    """Prioriza type.text de ESPN y cae a la descripción si no reconoce el tipo."""
    tipo = _clasificar_tipo_evento(type_text)
    if tipo != "otro":
        return tipo
    return _clasificar_tipo_evento(descripcion)


TIPOS_EVENTO_NEUTRALES = frozenset({"inicio", "entretiempo", "final"})


def _buscar_lado_en_mapa(
    equipo_lados: dict[Any, str] | None, raw_team_id: Any
) -> str | None:
    """Resuelve local/visitante desde un mapa de ids ESPN o dominio."""
    if not equipo_lados or raw_team_id is None:
        return None
    candidatos: list[Any] = [raw_team_id, str(raw_team_id)]
    if isinstance(raw_team_id, str) and raw_team_id.strip().isdigit():
        candidatos.append(int(raw_team_id.strip()))
    for candidato in candidatos:
        lado = equipo_lados.get(candidato)
        if lado in ("local", "visitante"):
            return lado
    return None


def _inferir_lado_por_texto(  # noqa: PLR0911 - casos paréntesis/mención/ambiguo
    texto: str, nombres_equipos: dict[str, str] | None
) -> str | None:
    """Infiere local/visitante si el texto menciona inequívocamente a un equipo."""
    if not texto or not nombres_equipos:
        return None
    texto_norm = _normalizar_texto_evento(texto)
    if not texto_norm:
        return None

    nombres_norm: list[tuple[str, str]] = []
    for nombre, lado in nombres_equipos.items():
        nombre_norm = _normalizar_texto_evento(nombre)
        if nombre_norm and lado in ("local", "visitante"):
            nombres_norm.append((nombre_norm, lado))
    if not nombres_norm:
        return None

    # Si viene entre paréntesis (formato ESPN "Jugador (Equipo) ..."), priorizar.
    for contenido in re.findall(r"\(([^)]+)\)", texto_norm):
        contenido_norm = _normalizar_texto_evento(contenido)
        for nombre_norm, lado in nombres_norm:
            if contenido_norm == nombre_norm:
                return lado

    menciona_local = any(
        nombre_norm in texto_norm and lado == "local" for nombre_norm, lado in nombres_norm
    )
    menciona_visitante = any(
        nombre_norm in texto_norm and lado == "visitante" for nombre_norm, lado in nombres_norm
    )
    if menciona_visitante and not menciona_local:
        return "visitante"
    if menciona_local and not menciona_visitante:
        return "local"
    return None


def _resolver_origen_evento(
    *,
    texto: str,
    raw_team_id: Any,
    tipo: str,
    equipo_lados: dict[Any, str] | None = None,
    nombres_equipos: dict[str, str] | None = None,
) -> str:
    """Determina local/visitante/neutral para un evento ESPN."""
    if tipo in TIPOS_EVENTO_NEUTRALES:
        return "neutral"

    lado = _buscar_lado_en_mapa(equipo_lados, raw_team_id) or _inferir_lado_por_texto(
        texto, nombres_equipos
    )
    # Fallback histórico: ESPN suele omitir team en keyEvents.
    return lado or "local"


def map_events(
    raw_plays: dict[str, Any],
    partido_id: int,
    equipo_map: dict[str, int] | None = None,
    equipo_lados: dict[Any, str] | None = None,
    nombres_equipos: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Mapea eventos (jugadas) de ESPN a lista de dicts para BD."""
    _ = equipo_map  # compatibilidad de firma; el lado se resuelve vía equipo_lados
    events = []
    items = raw_plays.get("items", []) if raw_plays else []

    for idx, play in enumerate(items, 1):
        if not isinstance(play, dict):
            continue
        # Tipo de evento (tolera variantes ESPN como "Goal - Header", "Penalty - Scored")
        type_text = _extraer_type_text(play.get("type"))
        descripcion = str(play.get("text") or "")
        tipo = _resolver_tipo_evento(type_text, descripcion)

        # Minuto
        clock = play.get("clock") if isinstance(play.get("clock"), dict) else {}
        minuto = normalize_minute(clock) or 0

        team_obj = play.get("team") if isinstance(play.get("team"), dict) else {}
        origen = _resolver_origen_evento(
            texto=descripcion,
            raw_team_id=team_obj.get("id"),
            tipo=tipo,
            equipo_lados=equipo_lados,
            nombres_equipos=nombres_equipos,
        )

        # Jugador para clave
        jugador = None
        athletes = play.get("athletes")
        if isinstance(athletes, list) and athletes and isinstance(athletes[0], dict):
            jugador = athletes[0].get("displayName")

        espn_event_key = generate_event_key(minuto, tipo, origen, jugador)

        events.append(
            {
                "id_partido": partido_id,
                "nro_evento": idx,
                "espn_event_key": espn_event_key,
                "tipo": tipo,
                "descripcion": descripcion,
                "minuto": minuto,
                "origen": origen,
            }
        )

    return events


def _to_int(value: Any, default: int = 0) -> int:
    """Convierte valores de stats ESPN (str/float/int) a entero de forma segura."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, int | float):
        return int(value)
    text = str(value).strip()
    if not text:
        return default
    try:
        return int(float(text))
    except ValueError:
        return default


def _stat_value(stats: dict[str, Any], *names: str) -> Any:
    """Busca el primer alias de stat presente en el dict de estadísticas."""
    for name in names:
        if name in stats and stats[name] is not None:
            return stats[name]
    return None


def _iter_standing_groups(node: dict[str, Any]):
    """Recorre recursivamente la respuesta de standings y yields (grupo, entries)."""
    if not isinstance(node, dict):
        return

    group_name = node.get("name") or node.get("abbreviation")
    standings = node.get("standings")

    if isinstance(standings, list):
        for child in standings:
            yield from _iter_standing_groups(child)
        return

    entries = None
    if isinstance(standings, dict):
        if isinstance(standings.get("entries"), list):
            entries = standings["entries"]
        elif isinstance(standings.get("teams"), list):
            entries = standings["teams"]
        group_name = standings.get("name") or group_name

    if entries is None:
        if isinstance(node.get("entries"), list):
            entries = node["entries"]
        elif isinstance(node.get("teams"), list):
            entries = node["teams"]

    if entries is not None:
        yield str(group_name or "General"), entries

    children = node.get("children")
    if isinstance(children, list):
        for child in children:
            yield from _iter_standing_groups(child)


def _map_standing_entry(
    entry: dict[str, Any], grupo: str, fallback_pos: int
) -> StandingEntryDTO | None:
    """Mapea una entrada de standings ESPN a StandingEntryDTO."""
    if not isinstance(entry, dict):
        return None

    team = entry.get("team") if isinstance(entry.get("team"), dict) else entry
    espn_team_id = team.get("id") or entry.get("id")
    if not espn_team_id:
        return None

    raw_stats = entry.get("stats") if isinstance(entry.get("stats"), list) else []
    stats: dict[str, Any] = {}
    for stat in raw_stats:
        if isinstance(stat, dict) and stat.get("name"):
            stats[str(stat["name"])] = stat.get("value")

    posicion = _to_int(_stat_value(stats, "rank", "position", "place"), fallback_pos)
    pj = _to_int(_stat_value(stats, "gamesPlayed", "played", "games", "matches"), 0)
    pg = _to_int(_stat_value(stats, "wins"), 0)
    pe = _to_int(_stat_value(stats, "ties", "draws"), 0)
    pp = _to_int(_stat_value(stats, "losses"), 0)
    gf = _to_int(_stat_value(stats, "pointsFor", "goalsFor"), 0)
    gc = _to_int(_stat_value(stats, "pointsAgainst", "goalsAgainst"), 0)
    dif_raw = _stat_value(stats, "pointDifferential", "goalDifferential", "goalDifference")
    dif = _to_int(dif_raw, gf - gc) if dif_raw is not None else gf - gc
    puntos = _to_int(_stat_value(stats, "points"), 0)
    forma_raw = _stat_value(stats, "form")

    return StandingEntryDTO(
        espn_team_id=str(espn_team_id),
        nombre=(team.get("displayName") or team.get("name") or team.get("shortDisplayName")),
        escudo_url=extract_logo(team),
        grupo=grupo,
        posicion=posicion,
        pj=pj,
        pg=pg,
        pe=pe,
        pp=pp,
        gf=gf,
        gc=gc,
        dif=dif,
        puntos=puntos,
        forma=str(forma_raw) if forma_raw is not None else None,
    )


def map_standings_dto(raw: dict[str, Any], slug: str | None = None) -> StandingsDTO:
    """Mapea respuesta raw de standings ESPN a StandingsDTO tipado."""
    if not isinstance(raw, dict):
        return StandingsDTO(slug=slug)

    equipos: list[StandingEntryDTO] = []
    for grupo, entries in _iter_standing_groups(raw):
        for idx, entry in enumerate(entries, start=1):
            standing = _map_standing_entry(entry, grupo, idx)
            if standing is not None:
                equipos.append(standing)

    nombre = raw.get("name")
    return StandingsDTO(
        slug=slug,
        nombre=str(nombre) if nombre else None,
        equipos=equipos,
    )


def map_standings(raw: dict[str, Any], competicion_id: int, temporada: int) -> list[dict[str, Any]]:
    """Mapea standings ESPN a lista de dicts listos para upsert en BD (wrapper de DTO)."""
    dto = map_standings_dto(raw)
    return [
        {
            "id_competicion": competicion_id,
            "id_equipo": None,  # Se resuelve en service via espn_team_id
            "espn_team_id": entry.espn_team_id,
            "temporada": temporada,
            "grupo": entry.grupo,
            "posicion": entry.posicion,
            "puntos": entry.puntos,
            "jugados": entry.pj,
            "ganados": entry.pg,
            "empatados": entry.pe,
            "perdidos": entry.pp,
            "goles_favor": entry.gf,
            "goles_contra": entry.gc,
            "diferencia_gol": entry.dif,
            "forma": entry.forma,
        }
        for entry in dto.equipos
    ]


def _map_team_stats(team_stat: dict[str, Any]) -> dict[str, Any]:
    """Mapea las estadísticas de un equipo del boxscore a nombres de dominio."""
    stats: dict[str, Any] = {}
    for stat in team_stat.get("statistics", []) or []:
        if not isinstance(stat, dict):
            continue
        name = str(stat.get("name", "")).lower()
        value = stat.get("value")
        if value is None:
            value = stat.get("displayValue")
        # `is not None` para no descartar un 0 real.
        if value is not None:
            stats[name] = value

    resultado: dict[str, Any] = {}
    for espn_key, domain_key in ESPN_STAT_TO_DOMAIN.items():
        if domain_key in resultado:
            continue  # ya se resolvió con un valor no None
        if espn_key in stats and stats[espn_key] is not None:
            resultado[domain_key] = stats[espn_key]
    return resultado


def _resolve_domain_team_id(raw_team_id: Any, equipo_map: dict[Any, int]) -> int | None:
    """Resuelve un id de equipo ESPN (str/int) contra equipo_map."""
    if raw_team_id is None:
        return None
    candidates: list[Any] = [raw_team_id, str(raw_team_id)]
    if isinstance(raw_team_id, str) and raw_team_id.lstrip("-").isdigit():
        candidates.append(int(raw_team_id))
    for key in candidates:
        if key in equipo_map:
            return equipo_map[key]
    return None


def _extract_key_event_player(ev: dict[str, Any]) -> str | None:
    """Extrae nombre de jugador desde `participants` o `athletes` de keyEvents."""
    for key in ("participants", "athletes"):
        items = ev.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            athlete = item.get("athlete") if isinstance(item.get("athlete"), dict) else item
            name = athlete.get("displayName") or athlete.get("name")
            if name:
                return str(name)
    return None


def map_summary(  # noqa: PLR0912 - ensambla eventos, stats y formaciones
    raw: ESPNSummaryDTO,
    partido_id: int,
    equipo_map: dict[str, int],
    equipo_lados: dict[Any, str] | None = None,
    nombres_equipos: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Mapea summary ESPN (eventos, stats, formaciones) a dict para BD."""
    result: dict[str, Any] = {
        "eventos": [],
        "estadisticas": {},
        "formaciones": {},
    }

    # ------------------------------------------------------------------
    # Eventos: ESPN los envía en `keyEvents` (lista) o en `plays` (dict
    # con `items`). Soportamos ambos y caemos a `plays` si keyEvents no
    # aporta eventos utilizables.
    # ------------------------------------------------------------------
    events: list[dict[str, Any]] = []

    if raw.keyEvents and isinstance(raw.keyEvents, list):
        events = _map_key_events(
            raw.keyEvents,
            partido_id,
            equipo_lados=equipo_lados,
            nombres_equipos=nombres_equipos,
        )
    if not events and raw.plays:
        events = map_events(
            raw.plays,
            partido_id,
            equipo_map,
            equipo_lados=equipo_lados,
            nombres_equipos=nombres_equipos,
        )

    result["eventos"] = events

    # ------------------------------------------------------------------
    # Estadísticas avanzadas (boxscore)
    # Claves normalizadas a minúscula + mapeo explícito a nombres de dominio.
    # Se guardan con clave str(id_equipo) para coincidir con JSONB.
    # ------------------------------------------------------------------
    if raw.boxscore and isinstance(raw.boxscore, dict) and raw.boxscore.get("teams"):
        for team_stat in raw.boxscore["teams"]:
            if not isinstance(team_stat, dict):
                continue
            team_obj = team_stat.get("team") if isinstance(team_stat.get("team"), dict) else {}
            domain_id = _resolve_domain_team_id(team_obj.get("id"), equipo_map)
            if domain_id is None:
                continue
            mapped_stats = _map_team_stats(team_stat)
            if mapped_stats:
                result["estadisticas"][str(domain_id)] = mapped_stats

    # ------------------------------------------------------------------
    # Formaciones (rosters): ESPN envía una lista de rosters. Los jugadores
    # pueden venir en `athletes` (formato plano) o en `roster` (formato real
    # de ESPN: [{starter, jersey, athlete: {...}, position: {...}}]).
    # Se guarda `esquema` aunque no haya jugadores publicados.
    # ------------------------------------------------------------------
    if raw.rosters and isinstance(raw.rosters, list):
        for roster in raw.rosters:
            if not isinstance(roster, dict):
                continue
            team_obj = roster.get("team") if isinstance(roster.get("team"), dict) else {}
            domain_id = _resolve_domain_team_id(team_obj.get("id"), equipo_map)
            if domain_id is None:
                continue

            formation = roster.get("formation") or ""
            raw_entries: list[Any] = []
            if isinstance(roster.get("athletes"), list) and roster["athletes"]:
                raw_entries = roster["athletes"]
            elif isinstance(roster.get("roster"), list):
                raw_entries = roster["roster"]
            if not formation and not raw_entries:
                continue

            starters = []
            substitutes = []
            for entry in raw_entries:
                if not isinstance(entry, dict):
                    continue
                nested = entry.get("athlete")
                athlete = nested if isinstance(nested, dict) else entry
                position = entry.get("position") or athlete.get("position")
                player_info = {
                    "nombre": athlete.get("displayName")
                    or athlete.get("fullName")
                    or athlete.get("name"),
                    "dorsal": entry.get("jersey") or athlete.get("jersey"),
                    "posicion": (
                        position.get("abbreviation") if isinstance(position, dict) else position
                    ),
                }
                if not player_info["nombre"]:
                    continue
                if entry.get("starter", athlete.get("starter", False)):
                    starters.append(player_info)
                else:
                    substitutes.append(player_info)

            result["formaciones"][str(domain_id)] = {
                "esquema": formation,
                "titulares": starters,
                "suplentes": substitutes,
            }

    return result


def map_h2h(raw: ESPNSummaryDTO) -> list[dict[str, Any]]:  # noqa: PLR0912 - normalización + mapeo de H2H
    """Extrae partidos head-to-head de `seasonseries` de ESPN.

    Devuelve una lista de dicts con:
      - espn_id, fecha_hora (ISO), estado, completado
      - competidores: [{home_away, team_id, team_name, team_short, logo, score}]
    Solo incluye eventos completados (finalizados) con al menos 2 competidores.
    """
    if not raw.seasonseries or not isinstance(raw.seasonseries, list):
        return []

    h2h: list[dict[str, Any]] = []
    for serie in raw.seasonseries:
        if not isinstance(serie, dict):
            continue
        # Normalizar claves de ESPN para que coincidan con los DTO Pydantic:
        #   id -> espn_id (campo requerido de H2HEventDTO)
        #   homeAway -> home_away (campo de H2HCompetitorDTO)
        eventos = serie.get("events")
        if isinstance(eventos, list):
            for ev in eventos:
                if not isinstance(ev, dict):
                    continue
                if "id" in ev and "espn_id" not in ev:
                    ev["espn_id"] = ev.pop("id")
                if "status" in ev and "estado" not in ev:
                    ev["estado"] = ev.pop("status")
                comps = ev.get("competitors")
                if isinstance(comps, list):
                    for c in comps:
                        if not isinstance(c, dict):
                            continue
                        if "homeAway" in c and "home_away" not in c:
                            c["home_away"] = c.pop("homeAway")
                        # Aplanar team.* -> team_id / team_name / team_short / logo
                        team = c.get("team")
                        if isinstance(team, dict):
                            if "id" in team and "team_id" not in c:
                                c["team_id"] = str(team.get("id"))
                            if "displayName" in team and "team_name" not in c:
                                c["team_name"] = team.get("displayName")
                            if "shortDisplayName" in team and "team_short" not in c:
                                c["team_short"] = team.get("shortDisplayName")
                            if "logo" in team and "logo" not in c:
                                c["logo"] = team.get("logo")
        try:
            series_dto = H2HSeriesDTO.model_validate(serie)
        except Exception:
            continue
        eventos_crudos = serie.get("events") if isinstance(serie.get("events"), list) else []
        for idx, ev in enumerate(series_dto.events):
            # completado se lee del crudo de ESPN (statusType.completed), no del DTO
            # (el DTO lo inicializa en False y ESPN no lo envía como campo plano).
            ev_crudo = eventos_crudos[idx] if idx < len(eventos_crudos) else {}
            st = ev_crudo.get("statusType", {}) if isinstance(ev_crudo, dict) else {}
            completado = bool(st.get("completed"))
            if not completado:
                continue
            comps = ev.competitors
            if len(comps) < MIN_COMPETIDORES_H2H:
                continue
            local = next((c for c in comps if c.home_away == "home"), comps[0])
            visitante = next(
                (c for c in comps if c.home_away == "away"),
                comps[1] if len(comps) > 1 else None,
            )
            if visitante is None:
                continue
            h2h.append(
                {
                    "espn_id": ev.espn_id,
                    "fecha_hora": ev.date,
                    "estado": ev.estado,
                    "completado": ev.completado,
                    "competidores": [
                        {
                            "home_away": local.home_away,
                            "team_id": local.team_id,
                            "team_name": local.team_name,
                            "team_short": local.team_short,
                            "logo": local.logo,
                            "score": local.score,
                        },
                        {
                            "home_away": visitante.home_away,
                            "team_id": visitante.team_id,
                            "team_name": visitante.team_name,
                            "team_short": visitante.team_short,
                            "logo": visitante.logo,
                            "score": visitante.score,
                        },
                    ],
                }
            )
    return h2h


def _map_key_events(
    key_events: list[dict[str, Any]],
    partido_id: int,
    equipo_lados: dict[Any, str] | None = None,
    nombres_equipos: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Mapea `keyEvents` de ESPN (lista) a eventos de dominio.

    Tolera eventos sin `text`, sin `team`, sin `participants`/`athletes` y
    con `clock.displayValue` vacío.
    """
    events: list[dict[str, Any]] = []

    for idx, ev in enumerate(key_events, 1):
        if not isinstance(ev, dict):
            continue
        type_text = _extraer_type_text(ev.get("type"))

        clock = ev.get("clock") if isinstance(ev.get("clock"), dict) else {}
        clock_value = clock.get("value")
        clock_display = clock.get("displayValue") or ""
        if (
            isinstance(clock_value, int | float)
            and not isinstance(clock_value, bool)
            and clock_value > 0
        ):
            minuto = int(clock_value) // 60
        else:
            minuto = normalize_minute({"displayValue": clock_display}) or 0

        descripcion = str(ev.get("text") or ev.get("shortText") or type_text or "")
        tipo = _resolver_tipo_evento(type_text, descripcion)

        team_obj = ev.get("team") if isinstance(ev.get("team"), dict) else {}
        origen = _resolver_origen_evento(
            texto=descripcion,
            raw_team_id=team_obj.get("id"),
            tipo=tipo,
            equipo_lados=equipo_lados,
            nombres_equipos=nombres_equipos,
        )

        jugador = _extract_key_event_player(ev)

        espn_event_key = generate_event_key(minuto, tipo, origen, jugador)

        events.append(
            {
                "id_partido": partido_id,
                "nro_evento": idx,
                "espn_event_key": espn_event_key,
                "tipo": tipo,
                "descripcion": descripcion,
                "minuto": minuto,
                "origen": origen,
            }
        )

    return events
