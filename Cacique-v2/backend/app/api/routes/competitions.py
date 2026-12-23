from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import async_session_maker, get_async_session
from app.models.competition import Competicion
from app.models.standing import Posicion
from app.models.team import Equipo
from app.schemas.competition import (
    CompetitionListResponse,
    CompetitionResponse,
    CompetitionSpecialization,
)
from app.schemas.sync import SyncResponse
from app.schemas.standing import StandingListResponse, StandingResponse
from app.services.sync_service import SyncService

router = APIRouter(prefix="/api/competitions", tags=["competitions"])


DEMO_SLUG = "sim.demo"
FRIENDLY_SLUG = "fifa.friendly"


@router.get("", response_model=CompetitionListResponse)
async def list_competitions(
    session: AsyncSession = Depends(get_async_session),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    include_demo: bool = Query(
        False, description="Incluir la competición de demostración (Copa Simulador)"
    ),
):
    """Lista todas las competiciones reales ordenadas por nombre, excluyendo la demo y amistosos por defecto."""
    stmt = (
        select(Competicion)
        .options(selectinload(Competicion.liga), selectinload(Competicion.copa))
        .limit(limit)
        .offset(offset)
    )

    # Excluir competición de demostración y amistoso internacional salvo que se pida explícitamente
    if not include_demo:
        stmt = stmt.where(Competicion.espn_slug != DEMO_SLUG)
    stmt = stmt.where(Competicion.espn_slug != FRIENDLY_SLUG)

    # Ordenar por nombre para que aparezcan todas las ligas/copas de forma estable
    stmt = stmt.order_by(Competicion.nombre.asc())

    result = await session.execute(stmt)
    comps = list(result.scalars().all())

    # Count total (respetando el mismo filtro de demo y amistoso)
    count_stmt = select(func.count(Competicion.id_competicion))
    if not include_demo:
        count_stmt = count_stmt.where(Competicion.espn_slug != DEMO_SLUG)
    count_stmt = count_stmt.where(Competicion.espn_slug != FRIENDLY_SLUG)
    total_result = await session.execute(count_stmt)
    total = total_result.scalar_one()

    response_comps = []
    for c in comps:
        spec = None
        if c.liga:
            spec = CompetitionSpecialization(
                tipo="liga",
                cantidad_fechas=c.liga.cantidad_fechas,
                formato_texto=c.liga.formato_texto,
            )
        elif c.copa:
            spec = CompetitionSpecialization(
                tipo="copa",
                existen_vueltas=c.copa.existen_vueltas,
            )

        response_comps.append(
            CompetitionResponse(
                id_competicion=c.id_competicion,
                espn_slug=c.espn_slug,
                nombre=c.nombre,
                temporada=c.temporada,
                pais=c.pais,
                logo_url=c.logo_url,
                especializacion=spec,
            )
        )

    return CompetitionListResponse(competiciones=response_comps, total=total)


@router.get("/{competicion_id}/standings", response_model=StandingListResponse)
async def get_standings(
    competicion_id: int,
    temporada: int | None = Query(None, description="Temporada (por defecto usa la más reciente)"),
    session: AsyncSession = Depends(get_async_session),
):
    """Obtiene tabla de posiciones de una competición.

    Si no se especifica temporada, se devuelve la más reciente con posiciones.
    Se filtran filas sin equipo real sincronizado (Equipo.espn_id IS NOT NULL).
    """
    # Verificar competición
    comp = await session.get(Competicion, competicion_id)
    if not comp:
        raise HTTPException(status_code=404, detail="Competición no encontrada")

    # Si no se pide temporada, usar la más reciente que tenga posiciones
    if temporada is None:
        max_temporada_stmt = select(func.max(Posicion.temporada)).where(
            Posicion.id_competicion == competicion_id
        )
        max_temporada_result = await session.execute(max_temporada_stmt)
        target_temporada = max_temporada_result.scalar_one_or_none()
        if target_temporada is None:
            target_temporada = comp.temporada
    else:
        target_temporada = temporada

    # Obtener posiciones con join a Equipo para filtrar solo equipos reales (espn_id IS NOT NULL)
    stmt = (
        select(Posicion)
        .join(Equipo, Equipo.id_equipo == Posicion.id_equipo)
        .where(
            Posicion.id_competicion == competicion_id,
            Posicion.temporada == target_temporada,
            Equipo.espn_id.isnot(None),
        )
        .order_by(Posicion.posicion.asc(), Posicion.puntos.desc(), Posicion.diferencia_gol.desc())
    )

    result = await session.execute(stmt)
    posiciones = list(result.scalars().all())

    # Enriquecer con datos de equipo
    equipo_ids = [p.id_equipo for p in posiciones]
    equipos_map = {}
    if equipo_ids:
        equipos_stmt = select(Equipo).where(Equipo.id_equipo.in_(equipo_ids))
        equipos_result = await session.execute(equipos_stmt)
        for eq in equipos_result.scalars().all():
            equipos_map[eq.id_equipo] = eq

    response_posiciones = []
    grupos = set()
    for p in posiciones:
        eq = equipos_map.get(p.id_equipo)
        response_posiciones.append(
            StandingResponse(
                id_posicion=p.id_posicion,
                id_competicion=p.id_competicion,
                id_equipo=p.id_equipo,
                temporada=p.temporada,
                grupo=p.grupo,
                posicion=p.posicion,
                puntos=p.puntos,
                jugados=p.jugados,
                ganados=p.ganados,
                empatados=p.empatados,
                perdidos=p.perdidos,
                goles_favor=p.goles_favor,
                goles_contra=p.goles_contra,
                diferencia_gol=p.diferencia_gol,
                forma=p.forma,
                updated_at=p.updated_at,
                equipo_nombre=eq.nombre if eq else None,
                equipo_escudo=eq.escudo_url if eq else None,
            )
        )
        grupos.add(p.grupo)

    return StandingListResponse(
        posiciones=response_posiciones,
        competicion_id=competicion_id,
        temporada=target_temporada,
        grupos=sorted(grupos),
    )


@router.post("/{competicion_id}/sync", response_model=SyncResponse)
async def sync_competition(
    competicion_id: int,
    request: dict = Body(default={}),
    session: AsyncSession = Depends(get_async_session),
):
    """Sincroniza los datos de una sola competición desde ESPN (partidos, posiciones, equipos)."""
    season_year = int((request or {}).get("season_year") or datetime.now().year)

    comp = await session.get(Competicion, competicion_id)
    if not comp:
        raise HTTPException(status_code=404, detail="Competición no encontrada")

    service = SyncService(async_session_maker)
    try:
        result = await service.sync_competition_by_slug(comp.espn_slug, season_year)
        return SyncResponse(
            competiciones=int(result.get("competiciones", 0) or 0),
            equipos=int(result.get("equipos", 0) or 0),
            partidos=int(result.get("partidos", 0) or 0),
            posiciones=int(result.get("posiciones", 0) or 0),
            errores=list(result.get("errores", []) or []),
            message=result.get("message"),
            competiciones_actualizadas=int(result.get("competiciones", 0) or 0),
            duracion_ms=int(result.get("duracion_ms", 0) or 0),
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error al sincronizar competición: {str(e)}"
        ) from e