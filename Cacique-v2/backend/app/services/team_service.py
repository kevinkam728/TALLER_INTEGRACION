from typing import Annotated

from fastapi import Depends
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_async_session
from app.models.match import Juega, Partido
from app.models.player import Jugador
from app.models.standing import Posicion
from app.repositories.standing import PosicionRepository
from app.repositories.team import EquipoRepository
from app.services.probability_engine import MotorProbabilistico


class TeamService:
    """Lectura (read-only) de la vista detallada de un equipo para 'Mis Equipos'."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.equipo_repo = EquipoRepository(session)
        self.posicion_repo = PosicionRepository(session)

    async def get_team_overview(self, id_equipo: int) -> dict | None:
        """Retorna datos reales de BD del equipo para la vista overview.

        No muta BD ni llama a ESPN. Todo proviene de tablas locales.
        """
        equipo = await self.equipo_repo.get(id_equipo)
        if equipo is None:
            return None

        # Posición más reciente (tabla actual) con nombre de competición
        posicion = await self.posicion_repo.get_latest_by_equipo(id_equipo)

        # Últimos 5 partidos finalizados
        ultimos = await self._recent_matches(id_equipo, estado="finalizado", limit=5)
        # Próximos 5 partidos programados
        proximos = await self._upcoming_matches(id_equipo, estado="programado", limit=5)

        # Rating Elo aproximado (mismo criterio que /api/teams/{id})
        elo_rating = await self._compute_elo(posicion)

        # Jugadores solo si hay filas reales para ese equipo
        jugadores = await self._jugadores(id_equipo)

        # Noticias del equipo (tabla noticia / noticia_equipo_sobre)
        noticias = await self._noticias(id_equipo)

        return {
            "id_equipo": equipo.id_equipo,
            "espn_id": equipo.espn_id,
            "nombre": equipo.nombre,
            "escudo_url": equipo.escudo_url,
            "pais": equipo.pais,
            "estadio": equipo.estadio,
            "director_tecnico": equipo.director_tecnico,
            "posicion_actual": (
                {
                    "posicion": posicion.posicion,
                    "competicion": (posicion.competicion.nombre if posicion.competicion else None),
                    "pj": posicion.jugados,
                    "g": posicion.ganados,
                    "e": posicion.empatados,
                    "p": posicion.perdidos,
                    "gf": posicion.goles_favor,
                    "gc": posicion.goles_contra,
                    "dg": posicion.diferencia_gol,
                    "pts": posicion.puntos,
                }
                if posicion
                else None
            ),
            "elo_rating": elo_rating,
            "proximos_partidos": proximos,
            "ultimos_resultados": ultimos,
            "noticias": noticias,
            "jugadores": jugadores,
            "tiene_jugadores": len(jugadores) > 0,
        }

    async def _recent_matches(self, id_equipo: int, estado: str, limit: int) -> list[dict]:
        stmt = (
            select(Partido)
            .options(
                selectinload(Partido.juega).selectinload(Juega.equipo),
                selectinload(Partido.competicion),
            )
            .join(Juega)
            .where(
                Juega.id_equipo == id_equipo,
                Partido.estado == estado,
            )
            .order_by(desc(Partido.hora_inicio))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return [self._format_match(m, id_equipo) for m in result.scalars().all()]

    async def _upcoming_matches(self, id_equipo: int, estado: str, limit: int) -> list[dict]:
        stmt = (
            select(Partido)
            .options(
                selectinload(Partido.juega).selectinload(Juega.equipo),
                selectinload(Partido.competicion),
            )
            .join(Juega)
            .where(
                Juega.id_equipo == id_equipo,
                Partido.estado == estado,
            )
            .order_by(Partido.hora_inicio)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return [self._format_match(m, id_equipo) for m in result.scalars().all()]

    @staticmethod
    def _format_match(m: Partido, id_equipo: int) -> dict:
        local = next((j.equipo for j in m.juega if j.tipo == "local"), None)
        visitante = next((j.equipo for j in m.juega if j.tipo == "visitante"), None)
        es_local = local is not None and local.id_equipo == id_equipo
        rival = visitante if es_local else local
        goles_equipo = m.resultado_local if es_local else m.resultado_visitante
        goles_rival = m.resultado_visitante if es_local else m.resultado_local
        if m.estado == "finalizado" and goles_equipo is not None and goles_rival is not None:
            if goles_equipo > goles_rival:
                resultado = "G"
            elif goles_equipo == goles_rival:
                resultado = "E"
            else:
                resultado = "P"
        else:
            resultado = None
        return {
            "id_partido": m.id_partido,
            "fecha_hora": m.hora_inicio.isoformat(),
            "competicion": m.competicion.nombre if m.competicion else None,
            "rival_nombre": rival.nombre if rival else None,
            "rival_escudo_url": rival.escudo_url if rival else None,
            "es_local": es_local,
            "estado": m.estado,
            "goles_equipo": goles_equipo,
            "goles_rival": goles_rival,
            "resultado": resultado,
        }

    async def _compute_elo(self, posicion: Posicion | None) -> float | None:
        if posicion is None:
            return None
        # Usar el MotorProbabilistico con una sesión auxiliar (mismo criterio que /api/teams/{id})
        from app.core.database import async_session_maker

        async with async_session_maker() as elo_session:
            engine = MotorProbabilistico(elo_session)
            return (
                engine.ELO_BASE
                + (posicion.puntos / 114.0 - 0.5) * 400
                + (posicion.diferencia_gol * 5)
            )

    async def _jugadores(self, id_equipo: int) -> list[dict]:
        stmt = select(Jugador).where(Jugador.id_equipo == id_equipo).order_by(Jugador.nombre)
        result = await self.session.execute(stmt)
        jugadores = list(result.scalars().all())
        return [
            {
                "id_jugador": j.id_jugador,
                "nombre": j.nombre,
                "posicion": j.posicion,
                "nacionalidad": j.nacionalidad,
                "espn_id": j.espn_id,
            }
            for j in jugadores
        ]

    async def _noticias(self, id_equipo: int) -> list[dict]:
        """Noticias reales del equipo desde tabla noticia / noticia_equipo_sobre."""
        from app.models.content import Noticia, NoticiaEquipoSobre

        stmt = (
            select(Noticia)
            .join(NoticiaEquipoSobre, NoticiaEquipoSobre.id_noticia == Noticia.id_noticia)
            .where(NoticiaEquipoSobre.id_equipo == id_equipo)
            .order_by(Noticia.fecha.desc())
            .limit(5)
        )
        result = await self.session.execute(stmt)
        noticias = list(result.scalars().all())
        return [
            {
                "id_noticia": n.id_noticia,
                "titulo": n.titulo,
                "contenido": n.contenido,
                "fecha": n.fecha.isoformat() if n.fecha else None,
                "external_url": n.external_url,
            }
            for n in noticias
        ]


async def get_team_service(
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> TeamService:
    return TeamService(session)
