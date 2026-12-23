import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import async_session_maker, get_async_session
from app.core.exceptions import DomainError, EnrichmentError, ExternalAPIError, NotFoundError
from app.models.match import Juega, Partido
from app.schemas.match import (
    CompetitionBasic,
    EnrichRequest,
    EnrichResponse,
    JuegaResponse,
    MatchBasicResponse,
    MatchDetailResponse,
    MatchListResponse,
    MatchProbabilityBasic,
    TeamBasic,
)
from app.services.match_detail_service import MatchDetailService
from app.services.sync_service import SyncService

router = APIRouter(prefix="/api/matches", tags=["matches"])
logger = logging.getLogger(__name__)


@router.get("", response_model=MatchListResponse)
async def list_matches(
    fecha: str | None = Query(
        None, description="Fecha en formato YYYY-MM-DD (zona horaria Argentina)"
    ),
    competicion_id: int | None = Query(None, description="Filtrar por ID de competición"),
    id_competicion: int | None = Query(
        None, description="Alias de competicion_id para filtrar por ID de competición"
    ),
    estado: str | None = Query(
        None,
        description="Filtrar por estado (programado, en_juego, medio_tiempo, finalizado, postergado, cancelado)",
    ),
    limit: int = Query(50, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_async_session),
):
    """Lista partidos con filtros opcionales. 100% read-only."""
    tz_ar = ZoneInfo("America/Argentina/Buenos_Aires")

    # id_competicion es alias de competicion_id
    if id_competicion is not None:
        competicion_id = id_competicion

    # Orden cronológico (fecha_hora ASC) cuando se filtra por competición para que el
    # fixture venga de la Fecha 1 en adelante; de lo contrario, más recientes primero.
    order_col = Partido.hora_inicio.asc() if competicion_id else Partido.hora_inicio.desc()

    stmt = (
        select(Partido)
        .options(
            selectinload(Partido.juega).selectinload(Juega.equipo),
            selectinload(Partido.competicion),
            selectinload(Partido.historial),
        )
        .order_by(order_col)
        .limit(limit)
        .offset(offset)
    )

    conditions = []
    if competicion_id:
        conditions.append(Partido.id_competicion == competicion_id)
    if estado:
        conditions.append(Partido.estado == estado)
    if fecha:
        try:
            # Día calendario completo en zona horaria Argentina (UTC-3)
            start = datetime.strptime(fecha, "%Y-%m-%d").replace(tzinfo=tz_ar)
            end = start + timedelta(days=1)
            # Convertir a UTC para comparar contra TIMESTAMPTZ
            start_utc = start.astimezone(ZoneInfo("UTC"))
            end_utc = end.astimezone(ZoneInfo("UTC"))
            conditions.append(Partido.hora_inicio >= start_utc)
            conditions.append(Partido.hora_inicio < end_utc)
        except ValueError:
            raise HTTPException(status_code=400, detail="Formato de fecha inválido. Use YYYY-MM-DD")

    if conditions:
        stmt = stmt.where(and_(*conditions))

    result = await session.execute(stmt)
    partidos = list(result.scalars().all())

    # Count total
    count_stmt = select(func.count(Partido.id_partido))
    if conditions:
        count_stmt = count_stmt.where(and_(*conditions))
    total_result = await session.execute(count_stmt)
    total = total_result.scalar_one()

    response_partidos = []
    for p in partidos:
        juega_list = []
        for j in p.juega:
            eq = j.equipo
            juega_list.append(
                JuegaResponse(
                    id_equipo=j.id_equipo,
                    tipo=j.tipo,
                    equipo=TeamBasic(
                        id_equipo=eq.id_equipo,
                        espn_id=eq.espn_id,
                        nombre=eq.nombre,
                        escudo_url=eq.escudo_url,
                        pais=eq.pais,
                    ),
                )
            )

        competicion = None
        if p.competicion is not None:
            competicion = CompetitionBasic(
                id_competicion=p.competicion.id_competicion,
                espn_slug=p.competicion.espn_slug,
                nombre=p.competicion.nombre,
                temporada=p.competicion.temporada,
                pais=p.competicion.pais,
                logo_url=p.competicion.logo_url,
            )

        probabilities = _latest_probability(p)

        response_partidos.append(
            MatchBasicResponse(
                id_partido=p.id_partido,
                id_competicion=p.id_competicion,
                espn_id=p.espn_id,
                hora_inicio=p.hora_inicio,
                estado=p.estado,
                resultado_local=p.resultado_local,
                resultado_visitante=p.resultado_visitante,
                minuto_juego=p.minuto_juego,
                arbitro=p.arbitro,
                jornada=p.jornada,
                juega=juega_list,
                competicion=competicion,
                probabilities=probabilities,
            )
        )

    return MatchListResponse(partidos=response_partidos, total=total, limit=limit, offset=offset)


def _latest_probability(partido: Partido) -> MatchProbabilityBasic | None:
    """Devuelve la probabilidad más reciente del partido (si existe)."""
    historial = list(partido.historial or [])
    if not historial:
        return None
    latest = max(historial, key=lambda h: h.timestamp)
    return MatchProbabilityBasic(
        prob_local=latest.prob_local,
        prob_empate=latest.prob_empate,
        prob_visitante=latest.prob_visitante,
    )


@router.get("/{partido_id}", response_model=MatchDetailResponse)
async def get_match_detail(
    partido_id: int,
):
    """Detalle completo de un partido (estadísticas, alineaciones, contexto, eventos)."""
    service = MatchDetailService(async_session_maker)
    detalle = await service.get_detail(partido_id)
    if not detalle:
        raise HTTPException(status_code=404, detail="Partido no encontrado")
    return detalle


@router.post("/{partido_id}/refresh", response_model=EnrichResponse)
async def refresh_match(
    partido_id: int,
):
    """Refresca bajo demanda el partido desde ESPN (eventos, stats, formaciones) e idempotente."""
    service = SyncService(async_session_maker)
    return await _run_enrichment(service, partido_id, force=True)


@router.post("/{partido_id}/enrich", response_model=EnrichResponse)
async def enrich_match(
    partido_id: int,
    request: EnrichRequest = Body(default=EnrichRequest()),
    session: AsyncSession = Depends(get_async_session),
):
    """Enriquece un partido bajo demanda (eventos, stats, formaciones)."""
    service = SyncService(async_session_maker)
    return await _run_enrichment(service, partido_id, force=request.force)


async def _run_enrichment(service: SyncService, partido_id: int, *, force: bool) -> EnrichResponse:
    """Ejecuta enrich_match y mapea excepciones de dominio a HTTP claros."""
    try:
        result = await service.enrich_match(partido_id, force=force)
        return EnrichResponse(**result)
    except NotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Partido {partido_id} no encontrado",
        ) from exc
    except ExternalAPIError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"No se pudo obtener datos de ESPN: {exc}",
        ) from exc
    except EnrichmentError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"No se pudo enriquecer el partido: {exc}",
        ) from exc
    except DomainError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("matches.enrichment.failed", extra={"partido_id": partido_id})
        raise HTTPException(
            status_code=500,
            detail="Error interno al actualizar el partido",
        ) from exc
