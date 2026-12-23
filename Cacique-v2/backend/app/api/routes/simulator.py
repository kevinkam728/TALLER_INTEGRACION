from fastapi import APIRouter, Depends, HTTPException, Body, Query
from pydantic import BaseModel, Field
from typing import Optional, List, Any, Dict
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.services.simulator_service import GestorSimulador, SimulatorState
from app.core.database import async_session_maker

router = APIRouter(prefix="/api/simulator", tags=["simulator"])

# Instancia global del gestor
simulator = GestorSimulador(async_session_maker)


class SimulatorStartRequest(BaseModel):
    match_id: Optional[int] = None
    auto_play: bool = True
    interval_seconds: float = Field(default=2.0, ge=0.1, le=60.0)


class SimulatorTickRequest(BaseModel):
    steps: int = Field(default=1, ge=1, le=90)


class SimulatorInjectRequest(BaseModel):
    tipo: str = Field(..., pattern="^(gol|tarjeta_amarilla|tarjeta_roja)$")
    origen: str = Field(default="local", pattern="^(local|visitante)$")
    minuto: Optional[int] = Field(default=None, ge=1, le=90)


class SimulatorStatusResponse(BaseModel):
    match_id: int
    exists: bool
    state: Optional[str] = None
    auto_play: Optional[bool] = None
    interval_seconds: Optional[float] = None
    current_minute: Optional[int] = None
    goals_local: Optional[int] = None
    goals_visitante: Optional[int] = None
    red_cards_local: Optional[int] = None
    red_cards_visitante: Optional[int] = None
    yellow_cards_local: Optional[int] = None
    yellow_cards_visitante: Optional[int] = None


class SimulatorActionResponse(BaseModel):
    match_id: int
    state: str
    minute: Optional[int] = None
    goals_local: Optional[int] = None
    goals_visitante: Optional[int] = None
    events: Optional[List[dict]] = None


class TeamStatsUpdateDTO(BaseModel):
    """Actualización parcial de estadísticas de un equipo (todos los campos opcionales)."""

    posesion: Optional[float] = Field(default=None, ge=0, le=100)
    remates_totales: Optional[int] = Field(default=None, ge=0)
    remates_al_arco: Optional[int] = Field(default=None, ge=0)
    corners: Optional[int] = Field(default=None, ge=0)
    faltas: Optional[int] = Field(default=None, ge=0)
    offsides: Optional[int] = Field(default=None, ge=0)
    tarjetas_amarillas: Optional[int] = Field(default=None, ge=0)
    tarjetas_rojas: Optional[int] = Field(default=None, ge=0)
    atajadas: Optional[int] = Field(default=None, ge=0)
    pases: Optional[int] = Field(default=None, ge=0)
    pases_precisos: Optional[int] = Field(default=None, ge=0)


class SimulatorStatsUpdateRequest(BaseModel):
    local: Optional[TeamStatsUpdateDTO] = None
    visitante: Optional[TeamStatsUpdateDTO] = None


class SimulatorStatsResponse(BaseModel):
    match_id: int
    stats: Dict[str, Dict[str, Any]]
    estadisticas: List[Dict[str, Any]]


class SimulatorLineupsResponse(BaseModel):
    match_id: int
    alineaciones: Dict[str, Any]
    esquemas: Optional[Dict[str, str]] = None


@router.get("/status")
async def get_simulator_status(
    match_id: Optional[int] = Query(None, description="ID del partido. Si no se proporciona, lista todas las simulaciones activas."),
):
    """
    GET /api/simulator/status?match_id=123 - Estado de una simulación específica
    GET /api/simulator/status - Lista todas las simulaciones activas
    """
    if match_id is not None:
        status = await simulator.get_status(match_id)
        return status
    
    # Listar todas
    simulations = await simulator.list_active_simulations()
    return {"simulations": simulations}


@router.post("/start", response_model=SimulatorActionResponse)
async def start_simulation(
    request: SimulatorStartRequest = Body(...),
):
    """
    Inicia una simulación.
    - Si match_id no se proporciona, crea un partido de demostración (espn_id con prefijo 'sim_')
    - auto_play: True = modo automático en background, False = solo paso a paso manual
    - interval_seconds: segundos reales por minuto simulado (solo en auto_play)
    """
    try:
        ctx = await simulator.start(
            match_id=request.match_id,
            auto_play=request.auto_play,
            interval_seconds=request.interval_seconds
        )
        return SimulatorActionResponse(
            match_id=ctx.config.match_id,
            state=ctx.state.value,
            minute=ctx.current_minute,
            goals_local=ctx.goals_local,
            goals_visitante=ctx.goals_visitante,
            events=[]
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error iniciando simulación: {str(e)}")


@router.post("/{match_id}/tick", response_model=SimulatorActionResponse)
async def tick_simulation(
    match_id: int,
    request: SimulatorTickRequest = Body(default=SimulatorTickRequest()),
):
    """
    Avanza la simulación manualmente 'steps' minutos.
    Solo funciona si la simulación existe (iniciada con POST /start).
    """
    try:
        result = await simulator.tick(match_id, request.steps)
        return SimulatorActionResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en tick: {str(e)}")


@router.post("/{match_id}/stop", response_model=SimulatorActionResponse)
async def stop_simulation(
    match_id: int,
):
    """
    Detiene (pausa) una simulación en ejecución automática.
    """
    try:
        result = await simulator.stop(match_id)
        return SimulatorActionResponse(
            match_id=result["match_id"],
            state=result["state"],
            minute=result.get("minute"),
            goals_local=result.get("goals_local"),
            goals_visitante=result.get("goals_visitante"),
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error deteniendo simulación: {str(e)}")


@router.post("/{match_id}/event", response_model=SimulatorActionResponse)
async def inject_simulation_event(
    match_id: int,
    request: SimulatorInjectRequest,
):
    """
    Inyecta un evento controlado (gol, tarjeta amarilla o roja) en una simulación.
    Solo aplica a partidos demo (`sim_*`).
    """
    try:
        result = await simulator.inject_event(
            match_id=match_id,
            tipo=request.tipo,
            origen=request.origen,
            minuto=request.minuto,
        )
        return SimulatorActionResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error inyectando evento: {str(e)}")


@router.patch("/{match_id}/stats", response_model=SimulatorStatsResponse)
async def update_simulation_stats(
    match_id: int,
    request: SimulatorStatsUpdateRequest,
):
    """Actualiza estadísticas persistidas de un partido demo (`sim_*`)."""
    local = (
        request.local.model_dump(exclude_unset=True, exclude_none=True)
        if request.local is not None
        else None
    )
    visitante = (
        request.visitante.model_dump(exclude_unset=True, exclude_none=True)
        if request.visitante is not None
        else None
    )
    if local is None and visitante is None:
        raise HTTPException(
            status_code=400,
            detail="Debés enviar estadísticas de local o visitante",
        )
    try:
        result = await simulator.update_stats(
            match_id=match_id, local=local, visitante=visitante
        )
        return SimulatorStatsResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error actualizando estadísticas: {str(e)}")


@router.post("/{match_id}/lineups/random", response_model=SimulatorLineupsResponse)
async def generate_random_simulator_lineups(
    match_id: int,
):
    """Genera/regenera alineaciones aleatorias persistidas para un partido demo (`sim_*`)."""
    try:
        result = await simulator.generate_random_lineups(match_id)
        return SimulatorLineupsResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generando alineaciones: {str(e)}")


@router.post("/{match_id}/halftime", response_model=SimulatorActionResponse)
async def force_simulation_halftime(
    match_id: int,
):
    """Fuerza el entretiempo de una simulación (minuto 45)."""
    try:
        result = await simulator.set_halftime(match_id)
        return SimulatorActionResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error forzando entretiempo: {str(e)}")


@router.post("/{match_id}/finish", response_model=SimulatorActionResponse)
async def finish_simulation_now(
    match_id: int,
):
    """Finaliza una simulación de inmediato (minuto 90)."""
    try:
        result = await simulator.finish(match_id)
        return SimulatorActionResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error finalizando simulación: {str(e)}")


@router.post("/{match_id}/reset", response_model=SimulatorActionResponse)
async def reset_simulation(
    match_id: int,
):
    """
    Reinicia una simulación desde cero:
    - Elimina eventos generados
    - Resetea partido a estado 'programado' 
    - Limpia historial de probabilidades
    """
    try:
        result = await simulator.reset(match_id)
        return SimulatorActionResponse(
            match_id=result["match_id"],
            state=result["state"],
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reiniciando simulación: {str(e)}")