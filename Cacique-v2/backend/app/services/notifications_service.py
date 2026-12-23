import logging
import re
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.match import Partido
from app.models.team import Equipo
from app.models.user import UsuarioEquipoSub
from app.repositories.match import PartidoRepository
from app.repositories.team import EquipoRepository
from app.repositories.user import UsuarioEquipoSubRepository
from app.schemas.news import NewsItemDTO
from app.schemas.notifications import (
    EquipoFavoritoNotificacion,
    NotificationItem,
    NotificationsResponse,
)
from app.services.news_service import NewsService, default_news_service

logger = logging.getLogger(__name__)

TZ_AR = ZoneInfo("America/Argentina/Buenos_Aires")

ESTADOS_EN_VIVO: frozenset[str] = frozenset({"en_juego", "medio_tiempo"})
VENTANA_PARTIDOS_HORAS = 24
VENTANA_NOTICIAS_HORAS = 72
LIMIT_DEFAULT = 30
LIMIT_MAX = 50
_MIN_TOKENS_CONSERVADOS = 2
_MIN_LONGITUD_TOKEN_DISTINTIVO = 4

CategoriaPartido = Literal["live", "upcoming", "finished"]

# Prefijos/siglas de club que se pueden quitar para obtener el nombre distintivo.
_PREFIJOS_CLUB: frozenset[str] = frozenset(
    {
        "club",
        "fc",
        "cf",
        "cd",
        "ac",
        "ca",
        "afc",
        "sc",
        "sd",
        "ud",
        "rcd",
        "as",
        "ssc",
        "ss",
        "acf",
        "fs",
        "bk",
        "if",
    }
)

# Modificadores iniciales que solo se quitan si quedan al menos 2 palabras.
_MODIFICADORES_PREFIJO: frozenset[str] = frozenset(
    {"atletico", "atletica", "deportivo", "deportiva", "sociedad", "asociacion"}
)

# Palabras genéricas que por sí solas nunca deben disparar una coincidencia.
_GENERICOS_EQUIPO: frozenset[str] = (
    _PREFIJOS_CLUB
    | _MODIFICADORES_PREFIJO
    | frozenset(
        {
            "de",
            "del",
            "la",
            "el",
            "los",
            "las",
            "y",
            "and",
            "the",
            "of",
            "sporting",
            "united",
            "city",
            "real",
            "inter",
            "union",
            "racing",
            "athletic",
        }
    )
)


def _to_utc(valor: datetime) -> datetime:
    """Normaliza un datetime a UTC (asume UTC si viene naive)."""
    if valor.tzinfo is None:
        return valor.replace(tzinfo=UTC)
    return valor.astimezone(UTC)


class NotificationsService:
    """Agregador read-only de notificaciones de equipos favoritos del usuario.

    Combina partidos (en vivo, próximos y recientes) con noticias de ESPN
    filtradas por los equipos favoritos, reutilizando `NewsService` y su caché.
    No escribe en BD ni crea tablas nuevas.
    """

    def __init__(
        self,
        session: AsyncSession,
        news_service: NewsService | None = None,
    ):
        self.session = session
        self.sub_repo = UsuarioEquipoSubRepository(session)
        self.equipo_repo = EquipoRepository(session)
        self.partido_repo = PartidoRepository(session)
        self.news_service = news_service or default_news_service

    async def get_notifications(
        self,
        id_usuario: int,
        limit: int = LIMIT_DEFAULT,
        now: datetime | None = None,
    ) -> NotificationsResponse:
        """Devuelve las notificaciones agregadas del usuario autenticado."""
        now_utc = _to_utc(now) if now is not None else datetime.now(UTC)
        limit = max(1, min(LIMIT_MAX, limit))

        favoritos = await self._get_favoritos(id_usuario)
        if not favoritos:
            return NotificationsResponse(
                items=[],
                total=0,
                live_count=0,
                favoritos_count=0,
                actualizado_en=now_utc,
            )

        favoritos_por_id = {eq.id_equipo: eq for eq in favoritos}
        partidos = await self.partido_repo.get_notification_candidates(
            list(favoritos_por_id.keys()),
            now_utc,
            window_hours=VENTANA_PARTIDOS_HORAS,
        )

        todos: list[NotificationItem] = []
        for partido in partidos:
            item = self._build_match_notification(partido, favoritos_por_id, now_utc)
            if item is not None:
                todos.append(item)

        noticias = await self._get_news_items(now_utc)
        vistos_news: set[str] = set()
        for noticia in noticias:
            if noticia.id in vistos_news:
                continue
            favorito = self._equipo_favorito_en_noticia(noticia, favoritos)
            if favorito is None:
                continue
            vistos_news.add(noticia.id)
            todos.append(self._build_news_notification(noticia, favorito))

        # En vivo primero; el resto intercalado por timestamp descendente.
        todos.sort(
            key=lambda it: (
                0 if it.categoria == "live" else 1,
                -_to_utc(it.timestamp).timestamp(),
            )
        )

        items = todos[:limit]
        live_count = sum(1 for it in items if it.categoria == "live")
        return NotificationsResponse(
            items=items,
            total=len(todos),
            live_count=live_count,
            favoritos_count=len(favoritos),
            actualizado_en=now_utc,
        )

    # ------------------------------------------------------------------
    # Favoritos
    # ------------------------------------------------------------------
    async def _get_favoritos(self, id_usuario: int) -> list[Equipo]:
        subs: list[UsuarioEquipoSub] = await self.sub_repo.get_by_usuario(id_usuario)
        if not subs:
            return []
        ids = list(dict.fromkeys(sub.id_equipo for sub in subs))
        equipos = await self.equipo_repo.get_by_ids(ids)
        por_id = {eq.id_equipo: eq for eq in equipos}
        return [por_id[id_eq] for id_eq in ids if id_eq in por_id]

    # ------------------------------------------------------------------
    # Partidos
    # ------------------------------------------------------------------
    def _categoria_partido(self, partido: Partido, now: datetime) -> CategoriaPartido | None:
        estado = (partido.estado or "").lower()
        hora = _to_utc(partido.hora_inicio)

        if estado in ESTADOS_EN_VIVO:
            return "live"
        if estado == "finalizado":
            if hora < now - timedelta(hours=VENTANA_PARTIDOS_HORAS):
                return None
            return "finished"
        if estado == "programado":
            if hora < now or hora > now + timedelta(hours=VENTANA_PARTIDOS_HORAS):
                return None
            return "upcoming"
        return None

    @staticmethod
    def _equipos_partido(partido: Partido) -> tuple[Any | None, Any | None]:
        local = None
        visitante = None
        for juega in partido.juega or []:
            equipo = getattr(juega, "equipo", None)
            if getattr(juega, "tipo", None) == "local":
                local = equipo
            elif getattr(juega, "tipo", None) == "visitante":
                visitante = equipo
        return local, visitante

    @staticmethod
    def _equipo_ref(equipo: Equipo | Any) -> EquipoFavoritoNotificacion:
        return EquipoFavoritoNotificacion(
            id_equipo=equipo.id_equipo,
            nombre=equipo.nombre,
            escudo_url=getattr(equipo, "escudo_url", None),
        )

    @staticmethod
    def _equipo_metadata(equipo: Any | None) -> dict[str, Any] | None:
        if equipo is None:
            return None
        return {
            "id_equipo": equipo.id_equipo,
            "nombre": equipo.nombre,
            "escudo_url": getattr(equipo, "escudo_url", None),
        }

    def _titulo_y_subtitulo_partido(
        self,
        partido: Partido,
        categoria: CategoriaPartido,
        favorito: Equipo,
        now: datetime,
    ) -> tuple[str, str]:
        local, visitante = self._equipos_partido(partido)
        if local is None or visitante is None:
            return "Partido", ""
        liga = partido.competicion.nombre if partido.competicion is not None else "Fútbol"
        rl = partido.resultado_local
        rv = partido.resultado_visitante
        if categoria == "live":
            if rl is not None and rv is not None:
                titulo = f"{local.nombre} {rl} - {rv} {visitante.nombre} · EN VIVO"
            else:
                titulo = f"{local.nombre} vs {visitante.nombre} · EN VIVO"
            minuto = partido.minuto_juego
            if minuto is not None:
                subtitulo = f"{liga} · Min {minuto}"
            elif (partido.estado or "").lower() == "medio_tiempo":
                subtitulo = f"{liga} · Medio tiempo"
            else:
                subtitulo = f"{liga} · En vivo"
            return titulo, subtitulo

        if categoria == "finished":
            if rl is not None and rv is not None:
                titulo = f"{local.nombre} {rl} - {rv} {visitante.nombre} · FINAL"
            else:
                titulo = f"{local.nombre} vs {visitante.nombre} · FINALIZADO"
            return titulo, f"{liga} · Finalizado"

        rival = visitante if favorito.id_equipo == local.id_equipo else local
        hora_ar = _to_utc(partido.hora_inicio).astimezone(TZ_AR)
        if hora_ar.date() == now.astimezone(TZ_AR).date():
            titulo = f"Juega hoy vs {rival.nombre}"
        else:
            titulo = f"Próximo partido vs {rival.nombre}"
        return titulo, f"{liga} · {hora_ar.strftime('%d/%m %H:%M')}"

    def _build_match_notification(
        self,
        partido: Partido,
        favoritos_por_id: dict[int, Equipo],
        now: datetime,
    ) -> NotificationItem | None:
        espn_id = str(partido.espn_id or "")
        if espn_id.startswith("sim_"):
            return None

        categoria = self._categoria_partido(partido, now)
        if categoria is None:
            return None

        local, visitante = self._equipos_partido(partido)
        if local is None or visitante is None:
            return None

        favorito: Equipo | None = None
        if local.id_equipo in favoritos_por_id:
            favorito = favoritos_por_id[local.id_equipo]
        elif visitante.id_equipo in favoritos_por_id:
            favorito = favoritos_por_id[visitante.id_equipo]
        if favorito is None:
            return None

        hora = _to_utc(partido.hora_inicio)
        liga = partido.competicion.nombre if partido.competicion is not None else "Fútbol"
        titulo, subtitulo = self._titulo_y_subtitulo_partido(partido, categoria, favorito, now)

        metadata: dict[str, Any] = {
            "estado": partido.estado,
            "resultado_local": partido.resultado_local,
            "resultado_visitante": partido.resultado_visitante,
            "minuto_juego": partido.minuto_juego,
            "es_local": favorito.id_equipo == local.id_equipo,
            "equipo_local": self._equipo_metadata(local),
            "equipo_visitante": self._equipo_metadata(visitante),
            "competicion": liga,
        }

        return NotificationItem(
            id=f"match:{partido.id_partido}:{partido.estado}",
            tipo="match",
            categoria=categoria,
            equipo_favorito=self._equipo_ref(favorito),
            titulo=titulo,
            subtitulo=subtitulo,
            url_destino=f"/matches/{partido.id_partido}",
            timestamp=hora,
            match_id=partido.id_partido,
            es_en_vivo=categoria == "live",
            es_externo=False,
            metadata=metadata,
        )

    # ------------------------------------------------------------------
    # Noticias
    # ------------------------------------------------------------------
    async def _get_news_items(self, now: datetime) -> list[NewsItemDTO]:
        try:
            raw = await self.news_service.get_noticias(idioma="es")
        except Exception as exc:  # noqa: BLE001 - ESPN caído no debe romper el agregador
            logger.warning("notifications.news.unavailable error=%s", exc)
            return []
        if not raw:
            return []

        cutoff = now - timedelta(hours=VENTANA_NOTICIAS_HORAS)
        recientes = [item for item in raw if _to_utc(item.fecha_publicacion) >= cutoff]
        # Si el caché solo tiene notas más viejas, se ofrecen igualmente.
        return recientes or list(raw)

    @staticmethod
    def _strip_accents(texto: str) -> str:
        return "".join(
            c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
        )

    @classmethod
    def _normalizar_para_match(cls, texto: str) -> str:
        """Minúsculas, sin tildes, solo alfanumérico separado por espacios."""
        base = cls._strip_accents((texto or "").lower())
        base = re.sub(r"[^a-z0-9]+", " ", base)
        return re.sub(r"\s+", " ", base).strip()

    @classmethod
    def _patrones_equipo(cls, nombre_equipo: str) -> list[str]:
        """Patrones distintivos de un equipo para matching con límite de palabra."""
        tokens = cls._normalizar_para_match(nombre_equipo).split()
        if not tokens:
            return []

        while len(tokens) > 1 and tokens[0] in _PREFIJOS_CLUB:
            tokens.pop(0)
        while len(tokens) > _MIN_TOKENS_CONSERVADOS and tokens[0] in _MODIFICADORES_PREFIJO:
            tokens.pop(0)

        if not tokens or all(t in _GENERICOS_EQUIPO for t in tokens):
            return []

        frase = " ".join(tokens)
        # Si el nombre incluye una palabra genérica (Real Madrid, Manchester City,
        # Atlético Madrid, etc.), exigir la frase completa y nunca la genérica sola.
        if any(t in _GENERICOS_EQUIPO for t in tokens):
            return [frase]

        patrones = [frase]
        if len(tokens) > 1:
            primero = tokens[0]
            if len(primero) >= _MIN_LONGITUD_TOKEN_DISTINTIVO and primero not in _GENERICOS_EQUIPO:
                patrones.append(primero)
            else:
                for token in tokens:
                    if (
                        len(token) >= _MIN_LONGITUD_TOKEN_DISTINTIVO
                        and token not in _GENERICOS_EQUIPO
                    ):
                        patrones.append(token)
                        break
        return list(dict.fromkeys(patrones))

    @classmethod
    def _menciona_equipo(cls, texto: str, nombre_equipo: str) -> bool:
        texto_norm = cls._normalizar_para_match(texto)
        if not texto_norm:
            return False
        for patron in cls._patrones_equipo(nombre_equipo):
            if re.search(rf"\b{re.escape(patron)}\b", texto_norm):
                return True
        return False

    @classmethod
    def _equipo_favorito_en_noticia(
        cls, noticia: NewsItemDTO, favoritos: list[Equipo]
    ) -> Equipo | None:
        texto = f"{noticia.titulo or ''} {noticia.resumen or ''}"
        for favorito in favoritos:
            if cls._menciona_equipo(texto, favorito.nombre):
                return favorito
        return None

    @staticmethod
    def _build_news_notification(noticia: NewsItemDTO, favorito: Equipo) -> NotificationItem:
        metadata: dict[str, Any] = {
            "news_id": noticia.id,
            "liga_slug": noticia.liga_slug,
            "liga_nombre": noticia.liga_nombre,
            "fuente": noticia.fuente,
        }
        return NotificationItem(
            id=f"news:{noticia.id}",
            tipo="news",
            categoria="news",
            equipo_favorito=NotificationsService._equipo_ref(favorito),
            titulo=noticia.titulo,
            subtitulo=f"{noticia.liga_nombre} · {noticia.fuente}",
            url_destino=str(noticia.url),
            timestamp=_to_utc(noticia.fecha_publicacion),
            news_id=noticia.id,
            es_en_vivo=False,
            es_externo=True,
            imagen_url=noticia.imagen_url,
            metadata=metadata,
        )
