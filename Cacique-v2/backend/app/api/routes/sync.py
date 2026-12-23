from datetime import date, datetime

from fastapi import APIRouter, Body, HTTPException, Query

from app.core.database import async_session_maker
from app.schemas.sync import SyncRequest, SyncResponse
from app.services.sync_service import SyncService

router = APIRouter(prefix="/api/sync", tags=["sync"])


def _parse_fecha(fecha: str | None) -> date | None:
    """Valida y convierte `fecha` (YYYY-MM-DD) a date; None significa hoy."""
    if not fecha:
        return None
    try:
        return datetime.strptime(fecha, "%Y-%m-%d").date()
    except ValueError as e:
        raise HTTPException(
            status_code=400, detail="Formato de fecha inválido. Use YYYY-MM-DD"
        ) from e


def _to_response(result: dict) -> SyncResponse:
    """Normaliza las estadísticas del service al contrato SyncResponse."""
    partidos = int(result.get("partidos", result.get("partidos_procesados", 0)) or 0)
    return SyncResponse(
        competiciones=int(result.get("competiciones", 0) or 0),
        equipos=int(result.get("equipos", 0) or 0),
        partidos=partidos,
        posiciones=int(result.get("posiciones", 0) or 0),
        partidos_procesados=int(result.get("partidos_procesados", partidos) or 0),
        partidos_actualizados=int(result.get("partidos_actualizados", partidos) or 0),
        partidos_enriquecidos=int(result.get("partidos_enriquecidos", 0) or 0),
        probabilidades_calculadas=int(result.get("probabilidades_calculadas", 0) or 0),
        errores=list(result.get("errores", []) or []),
        cached=result.get("cached"),
        message=result.get("message"),
        mensaje=f"{partidos} partidos sincronizados",
        competiciones_actualizadas=int(result.get("competiciones", 0) or 0),
        duracion_ms=int(result.get("duracion_ms", 0) or 0),
    )


@router.post("/fixtures", response_model=SyncResponse)
async def sync_fixtures(
    request: SyncRequest = Body(default=SyncRequest()),
):
    """Sincronización manual de catálogo, fixtures y posiciones (sin requerir admin)."""
    from datetime import datetime

    season_year = request.season_year or datetime.now().year
    service = SyncService(async_session_maker)
    try:
        result = await service.sync_catalog_and_fixtures(season_year)
        return _to_response(result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en sincronización: {str(e)}") from e


@router.post("/today", response_model=SyncResponse)
async def sync_today(
    fecha: str | None = Body(default=None, embed=True),
    fecha_query: str | None = Query(default=None, alias="fecha"),
):
    """Sincronización real de los partidos del día desde ESPN (público, sin admin)."""
    target_date = _parse_fecha(fecha or fecha_query)
    service = SyncService(async_session_maker)
    try:
        result = await service.sync_today_matches(target_date)
        return _to_response(result)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error en sincronización del día: {str(e)}"
        ) from e


@router.post("/live", response_model=SyncResponse)
async def sync_live(
    fecha: str | None = Body(default=None, embed=True),
    fecha_query: str | None = Query(default=None, alias="fecha"),
):
    """Sincronización manual de los partidos reales de una fecha (por defecto hoy)."""
    target_date = _parse_fecha(fecha or fecha_query)
    service = SyncService(async_session_maker)
    try:
        result = await service.sync_today_matches(target_date)
        return _to_response(result)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error en sincronización en vivo: {str(e)}"
        ) from e
