from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_async_session
from app.schemas.team import (
    TeamListResponse,
    TeamDetail,
    TeamBasic,
    PlayerListResponse,
    TeamOverview,
)
from app.models.team import Equipo
from app.models.player import Jugador
from app.models.match import Partido, Juega
from app.services.team_service import TeamService

router = APIRouter(prefix="/api/teams", tags=["teams"])


@router.get("", response_model=TeamListResponse)
async def list_teams(
    session: Annotated[AsyncSession, Depends(get_async_session)],
    nombre: Optional[str] = Query(None, description="Filtrar por nombre del equipo"),
    competicion_id: Optional[int] = Query(None, description="Filtrar por competición"),
    limit: int = Query(50, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Lista equipos con paginación y filtros opcionales."""
    stmt = select(Equipo).order_by(Equipo.nombre).limit(limit).offset(offset)

    if nombre:
        stmt = stmt.where(Equipo.nombre.ilike(f"%{nombre}%"))

    if competicion_id:
        # Filtrar equipos que participan en la competición
        from app.models.match import Partido, Juega
        from app.models.competition import Competicion

        subq = (
            select(Juega.id_equipo)
            .join(Partido, Partido.id_partido == Juega.id_partido)
            .where(Partido.id_competicion == competicion_id)
            .distinct()
        )
        stmt = stmt.where(Equipo.id_equipo.in_(subq))

    result = await session.execute(stmt)
    equipos = list(result.scalars().all())

    # Count total
    count_stmt = select(func.count(Equipo.id_equipo))
    if nombre:
        count_stmt = count_stmt.where(Equipo.nombre.ilike(f"%{nombre}%"))
    if competicion_id:
        from app.models.match import Partido, Juega

        subq = (
            select(Juega.id_equipo)
            .join(Partido, Partido.id_partido == Juega.id_partido)
            .where(Partido.id_competicion == competicion_id)
            .distinct()
        )
        count_stmt = count_stmt.where(Equipo.id_equipo.in_(subq))

    total_result = await session.execute(count_stmt)
    total = total_result.scalar_one()

    return TeamListResponse(
        equipos=[TeamBasic.model_validate(e) for e in equipos],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{team_id}", response_model=TeamDetail)
async def get_team(
    team_id: int,
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Detalle de un equipo: info, últimos/próximos partidos, plantel y Elo."""
    from sqlalchemy import desc

    stmt = select(Equipo).options(selectinload(Equipo.jugadores)).where(Equipo.id_equipo == team_id)
    result = await session.execute(stmt)
    equipo = result.scalar_one_or_none()

    if not equipo:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")

    # Últimos partidos finalizados
    stmt = (
        select(Partido)
        .options(selectinload(Partido.juega).selectinload(Juega.equipo))
        .join(Juega)
        .where(
            and_(
                Juega.id_equipo == team_id,
                Partido.estado == "finalizado",
            )
        )
        .order_by(desc(Partido.hora_inicio))
        .limit(5)
    )
    result = await session.execute(stmt)
    recent_matches = list(result.scalars().all())

    # Próximos partidos
    stmt = (
        select(Partido)
        .options(selectinload(Partido.juega).selectinload(Juega.equipo))
        .join(Juega)
        .where(
            and_(
                Juega.id_equipo == team_id,
                Partido.estado == "programado",
            )
        )
        .order_by(Partido.hora_inicio)
        .limit(3)
    )
    result = await session.execute(stmt)
    upcoming_matches = list(result.scalars().all())

    # Calcular Elo aproximado (basado en posición y resultados)
    elo_rating = None
    from app.services.probability_engine import MotorProbabilistico
    from app.core.database import async_session_maker

    async with async_session_maker() as elo_session:
        engine = MotorProbabilistico(elo_session)
        # Buscar posición más reciente
        from app.models.standing import Posicion

        stmt = (
            select(Posicion)
            .where(Posicion.id_equipo == team_id)
            .order_by(desc(Posicion.temporada), desc(Posicion.updated_at))
            .limit(1)
        )
        result = await elo_session.execute(stmt)
        posicion = result.scalar_one_or_none()
        if posicion:
            elo_rating = (
                engine.ELO_BASE
                + (posicion.puntos / 114.0 - 0.5) * 400
                + posicion.diferencia_gol * 5
            )

    # Plantel
    plantel = [
        {
            "id_jugador": j.id_jugador,
            "nombre": j.nombre,
            "posicion": j.posicion,
            "nacionalidad": j.nacionalidad,
            "espn_id": j.espn_id,
        }
        for j in equipo.jugadores
    ]

    # Formatear partidos
    def format_match(m: Partido) -> dict:
        local = next((j.equipo for j in m.juega if j.tipo == "local"), None)
        visitante = next((j.equipo for j in m.juega if j.tipo == "visitante"), None)
        return {
            "id_partido": m.id_partido,
            "fecha": m.hora_inicio.isoformat(),
            "estado": m.estado,
            "local": local.nombre if local else "",
            "visitante": visitante.nombre if visitante else "",
            "resultado": f"{m.resultado_local}-{m.resultado_visitante}"
            if m.resultado_local is not None
            else "vs",
        }

    from app.schemas.team import TeamDetail, TeamBasic

    return TeamDetail(
        id_equipo=equipo.id_equipo,
        espn_id=equipo.espn_id,
        nombre=equipo.nombre,
        escudo_url=equipo.escudo_url,
        pais=equipo.pais,
        estadio=equipo.estadio,
        director_tecnico=equipo.director_tecnico,
        elo_rating=elo_rating,
        ultimos_partidos=[format_match(m) for m in recent_matches],
        proximos_partidos=[format_match(m) for m in upcoming_matches],
        plantel=plantel,
    )


@router.get("/{team_id}/players", response_model=PlayerListResponse)
async def get_team_players(
    team_id: int,
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Obtiene la plantilla de un equipo."""
    # Verificar que el equipo existe
    equipo = await session.get(Equipo, team_id)
    if not equipo:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")

    stmt = select(Jugador).where(Jugador.id_equipo == team_id).order_by(Jugador.nombre)
    result = await session.execute(stmt)
    jugadores = list(result.scalars().all())

    from app.schemas.team import PlayerListResponse, PlayerBasic

    return PlayerListResponse(
        jugadores=[PlayerBasic.model_validate(j) for j in jugadores],
        total=len(jugadores),
    )


@router.get("/{team_id}/overview", response_model=TeamOverview)
async def get_team_overview(
    team_id: int,
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> TeamOverview:
    """Vista de lectura de un equipo para 'Mis Equipos'.

    100 % read-only: solo lee BD (equipo, posición, partidos, plantel, Elo).
    Nunca llama a ESPN ni muta la base de datos.
    """
    service = TeamService(session)
    data = await service.get_team_overview(team_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")
    return TeamOverview.model_validate(data)
