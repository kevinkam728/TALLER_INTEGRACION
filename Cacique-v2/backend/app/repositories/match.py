from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Integer, and_, case, cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.match import Juega, Partido
from app.repositories.base import BaseRepository

_EQUIPOS_H2H = 2  # un partido H2H involucra exactamente a 2 equipos distintos
_ENRICHMENT_META_KEY = "_enrichment"
_INTENTOS_INCOMPLETOS_KEY = "intentos_incompletos"


class PartidoRepository(BaseRepository[Partido]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Partido)

    async def upsert_by_espn_id(self, data: dict) -> Partido:
        """Upsert por espn_id (único)."""
        stmt = insert(Partido).values(**data)
        stmt = stmt.on_conflict_do_update(
            index_elements=["espn_id"],
            set_={
                "id_competicion": stmt.excluded.id_competicion,
                "hora_inicio": stmt.excluded.hora_inicio,
                "estado": stmt.excluded.estado,
                "resultado_local": stmt.excluded.resultado_local,
                "resultado_visitante": stmt.excluded.resultado_visitante,
                "minuto_juego": stmt.excluded.minuto_juego,
                "arbitro": stmt.excluded.arbitro,
                "jornada": stmt.excluded.jornada,
                "detalles_avanzados": stmt.excluded.detalles_avanzados,
                "enriquecido_at": stmt.excluded.enriquecido_at,
            },
        ).returning(Partido)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def get_by_espn_id(self, espn_id: str) -> Partido | None:
        stmt = select(Partido).where(Partido.espn_id == espn_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_live_candidates(self) -> list[Partido]:
        """
        Partidos candidatos para sync en vivo:
        - Todos en 'en_juego' o 'medio_tiempo' sin límite de antigüedad
        - 'programado' con hora_inicio entre now-24h y now+30m
        """
        now = datetime.now(ZoneInfo("UTC"))
        stmt = select(Partido).where(
            or_(
                Partido.estado.in_(["en_juego", "medio_tiempo"]),
                and_(
                    Partido.estado == "programado",
                    Partido.hora_inicio >= now - timedelta(hours=24),
                    Partido.hora_inicio <= now + timedelta(minutes=30),
                ),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_pending_enrichment_candidates(
        self,
        *,
        limit: int = 12,
        finalizado_days: int = 30,
        programado_window_hours: float = 3.0,
        retry_cooldown_seconds: int = 600,
        max_attempts: int = 3,
    ) -> list[Partido]:
        """Partidos reales pendientes de enriquecer, priorizados para el job de barrido.

        Orden: 1º en_juego/medio_tiempo, 2º finalizado reciente, 3º programado cercano.
        Excluye espn_id vacío y simulaciones (`sim_*`).
        """
        now = datetime.now(ZoneInfo("UTC"))
        det = cast(Partido.detalles_avanzados, JSONB)
        empty_obj = func.jsonb_build_object()
        empty_arr = func.jsonb_build_array()
        stats = det.op("->")("estadisticas")
        formaciones = det.op("->")("formaciones")
        h2h = det.op("->")("h2h")

        stats_missing = or_(
            func.coalesce(func.jsonb_typeof(stats), "null") != "object",
            func.coalesce(stats, empty_obj) == empty_obj,
        )
        formaciones_missing = or_(
            func.coalesce(func.jsonb_typeof(formaciones), "null") != "object",
            func.coalesce(formaciones, empty_obj) == empty_obj,
        )
        h2h_missing = or_(
            func.coalesce(func.jsonb_typeof(h2h), "null") != "array",
            func.coalesce(h2h, empty_arr) == empty_arr,
        )
        incompleto = or_(stats_missing, formaciones_missing, h2h_missing)

        intentos_txt = det.op("->")(_ENRICHMENT_META_KEY).op("->>")(_INTENTOS_INCOMPLETOS_KEY)
        intentos = func.coalesce(cast(intentos_txt, Integer), 0)

        es_real = and_(
            Partido.espn_id.isnot(None),
            Partido.espn_id != "",
            func.left(Partido.espn_id, 4) != "sim_",
        )
        en_vivo = Partido.estado.in_(["en_juego", "medio_tiempo"])
        finalizado_reciente = and_(
            Partido.estado == "finalizado",
            Partido.hora_inicio >= now - timedelta(days=finalizado_days),
        )
        programado_cercano = and_(
            Partido.estado == "programado",
            Partido.hora_inicio >= now - timedelta(minutes=30),
            Partido.hora_inicio <= now + timedelta(hours=programado_window_hours),
        )
        pendiente = or_(Partido.detalles_avanzados.is_(None), incompleto)
        reintento_habilitado = or_(
            Partido.enriquecido_at.is_(None),
            and_(
                intentos < max_attempts,
                Partido.enriquecido_at <= now - timedelta(seconds=retry_cooldown_seconds),
            ),
        )
        prioridad = case((en_vivo, 0), (Partido.estado == "finalizado", 1), else_=2)
        orden_programado = case(
            (Partido.estado == "programado", Partido.hora_inicio),
            else_=None,
        ).asc()

        stmt = (
            select(Partido)
            .where(
                es_real,
                or_(en_vivo, finalizado_reciente, programado_cercano),
                pendiente,
                reintento_habilitado,
            )
            .order_by(
                prioridad,
                orden_programado.nulls_last(),
                Partido.hora_inicio.desc(),
                Partido.id_partido.desc(),
            )
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_notification_candidates(
        self,
        ids_equipo: list[int],
        now: datetime,
        window_hours: int = 24,
    ) -> list[Partido]:
        """Partidos relevantes para notificaciones de una lista de equipos.

        Incluye:
        - En vivo (`en_juego`, `medio_tiempo`) sin límite de antigüedad.
        - Finalizados recientes (últimas `window_hours` horas).
        - Próximos a jugar dentro de las próximas `window_hours` horas.

        Excluye partidos simulados (`espn_id` con prefijo `sim_`).
        """
        from sqlalchemy.orm import selectinload

        if not ids_equipo:
            return []

        es_real = and_(
            Partido.espn_id.isnot(None),
            Partido.espn_id != "",
            func.left(Partido.espn_id, 4) != "sim_",
        )
        en_vivo = Partido.estado.in_(["en_juego", "medio_tiempo"])
        finalizado_reciente = and_(
            Partido.estado == "finalizado",
            Partido.hora_inicio >= now - timedelta(hours=window_hours),
        )
        proximo = and_(
            Partido.estado == "programado",
            Partido.hora_inicio >= now,
            Partido.hora_inicio <= now + timedelta(hours=window_hours),
        )

        stmt = (
            select(Partido)
            .join(Juega, Juega.id_partido == Partido.id_partido)
            .options(
                selectinload(Partido.juega).selectinload(Juega.equipo),
                selectinload(Partido.competicion),
            )
            .where(
                Juega.id_equipo.in_(ids_equipo),
                es_real,
                or_(en_vivo, finalizado_reciente, proximo),
            )
            .distinct()
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all())

    async def get_by_competicion_and_date_range(
        self,
        id_competicion: int,
        start_date: datetime,
        end_date: datetime,
    ) -> list[Partido]:
        stmt = select(Partido).where(
            and_(
                Partido.id_competicion == id_competicion,
                Partido.hora_inicio >= start_date,
                Partido.hora_inicio <= end_date,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_with_details(self, id_partido: int) -> Partido | None:
        """Obtiene partido con relaciones cargadas (equipos, eventos, historial, competicion)."""
        from sqlalchemy.orm import selectinload
        stmt = (
            select(Partido)
            .options(
                selectinload(Partido.juega).selectinload(Juega.equipo),
                selectinload(Partido.eventos),
                selectinload(Partido.historial),
                selectinload(Partido.competicion),
            )
            .where(Partido.id_partido == id_partido)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def filter_matches(
        self,
        fecha: str | None = None,
        competicion_id: int | None = None,
        estado: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Partido]:
        """Filtra partidos para API (read-only)."""
        from sqlalchemy.orm import selectinload
        tz_ar = ZoneInfo("America/Argentina/Buenos_Aires")

        stmt = (
            select(Partido)
            .options(selectinload(Partido.juega).selectinload(Juega.equipo))
            .order_by(Partido.hora_inicio.desc())
            .limit(limit)
            .offset(offset)
        )

        conditions = []
        if competicion_id:
            conditions.append(Partido.id_competicion == competicion_id)
        if estado:
            conditions.append(Partido.estado == estado)
        if fecha:
            # Interpretar fecha en TZ Argentina
            try:
                start = datetime.strptime(fecha, "%Y-%m-%d").replace(tzinfo=tz_ar)
                end = start + timedelta(days=1)
                # Convertir a UTC para comparar en BD
                start_utc = start.astimezone(ZoneInfo("UTC"))
                end_utc = end.astimezone(ZoneInfo("UTC"))
                conditions.append(
                    and_(Partido.hora_inicio >= start_utc, Partido.hora_inicio < end_utc)
                )
            except ValueError:
                pass

        if conditions:
            stmt = stmt.where(and_(*conditions))

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_filtered(
        self,
        fecha: str | None = None,
        competicion_id: int | None = None,
        estado: str | None = None,
    ) -> int:
        tz_ar = ZoneInfo("America/Argentina/Buenos_Aires")
        stmt = select(func.count(Partido.id_partido))
        conditions = []
        if competicion_id:
            conditions.append(Partido.id_competicion == competicion_id)
        if estado:
            conditions.append(Partido.estado == estado)
        if fecha:
            try:
                start = datetime.strptime(fecha, "%Y-%m-%d").replace(tzinfo=tz_ar)
                end = start + timedelta(days=1)
                start_utc = start.astimezone(ZoneInfo("UTC"))
                end_utc = end.astimezone(ZoneInfo("UTC"))
                conditions.append(
                    and_(Partido.hora_inicio >= start_utc, Partido.hora_inicio < end_utc)
                )
            except ValueError:
                pass
        if conditions:
            stmt = stmt.where(and_(*conditions))
        result = await self.session.execute(stmt)
        return result.scalar_one()


    async def get_partidos_finalizados_por_equipo(
        self, id_equipo: int, limit: int = 10
    ) -> list[Partido]:
        """Últimos partidos finalizados de un equipo (para racha), ordenados desc por fecha."""
        from sqlalchemy.orm import selectinload

        stmt = (
            select(Partido)
            .join(Juega, Juega.id_partido == Partido.id_partido)
            .options(
                selectinload(Partido.juega).selectinload(Juega.equipo),
            )
            .where(
                Juega.id_equipo == id_equipo,
                Partido.estado == "finalizado",
            )
            .order_by(Partido.hora_inicio.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all())

    async def get_partidos_h2h(
        self, id_equipo_a: int, id_equipo_b: int, limit: int = 5
    ) -> list[Partido]:
        """Partidos finalizados donde ambos equipos se enfrentaron (H2H)."""
        from sqlalchemy import func
        from sqlalchemy.orm import selectinload

        stmt = (
            select(Partido)
            .join(Juega, Juega.id_partido == Partido.id_partido)
            .options(
                selectinload(Partido.juega).selectinload(Juega.equipo),
            )
            .where(
                Partido.estado == "finalizado",
                Juega.id_equipo.in_([id_equipo_a, id_equipo_b]),
            )
            .group_by(Partido.id_partido)
            .having(func.count(func.distinct(Juega.id_equipo)) == _EQUIPOS_H2H)
            .order_by(Partido.hora_inicio.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all())


class JuegaRepository(BaseRepository[Juega]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Juega)

    async def upsert(self, id_partido: int, id_equipo: int, tipo: str) -> Juega:
        stmt = insert(Juega).values(
            id_partido=id_partido,
            id_equipo=id_equipo,
            tipo=tipo,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["id_partido", "tipo"],
            set_={"id_equipo": stmt.excluded.id_equipo},
        ).returning(Juega)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def get_by_partido(self, id_partido: int) -> list[Juega]:
        stmt = select(Juega).where(Juega.id_partido == id_partido)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())