from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select as sql_select, desc
from typing import Any

from app.core.database import get_async_session
from app.models.historial import Historial
from app.services.probability_engine import MotorProbabilistico

router = APIRouter(prefix="/api/matches", tags=["probabilities"])


@router.get("/{match_id}/probabilities")
async def get_match_probabilities(
    match_id: int,
    session: AsyncSession = Depends(get_async_session),
):
    """
    Obtiene la última probabilidad y la serie histórica de `historial` 
    para graficar la evolución minuto a minuto.
    100% read-only.
    """
    # Verificar que el partido existe
    from app.models.match import Partido
    partido = await session.get(Partido, match_id)
    if not partido:
        raise HTTPException(status_code=404, detail="Partido no encontrado")
    
    # Última probabilidad
    stmt = (
        sql_select(Historial)
        .where(Historial.id_partido == match_id)
        .order_by(desc(Historial.timestamp))
        .limit(1)
    )
    result = await session.execute(stmt)
    latest = result.scalar_one_or_none()
    
    # Serie histórica completa
    stmt = (
        sql_select(Historial)
        .where(Historial.id_partido == match_id)
        .order_by(Historial.timestamp)
    )
    result = await session.execute(stmt)
    history = list(result.scalars().all())
    
    return {
        "match_id": match_id,
        "current": {
            "prob_local": latest.prob_local if latest else None,
            "prob_empate": latest.prob_empate if latest else None,
            "prob_visitante": latest.prob_visitante if latest else None,
            "timestamp": latest.timestamp.isoformat() if latest else None,
        } if latest else None,
        "history": [
            {
                "timestamp": h.timestamp.isoformat(),
                "prob_local": h.prob_local,
                "prob_empate": h.prob_empate,
                "prob_visitante": h.prob_visitante,
            }
            for h in history
        ],
        "match_state": {
            "estado": partido.estado,
            "resultado_local": partido.resultado_local,
            "resultado_visitante": partido.resultado_visitante,
            "minuto_juego": partido.minuto_juego,
        }
    }


@router.post("/{match_id}/probabilities/recalculate")
async def recalculate_match_probabilities(
    match_id: int,
    session: AsyncSession = Depends(get_async_session),
):
    """
    Fuerza el recálculo de MotorProbabilistico y devuelve el resultado.
    POST = escritura permitida.
    """
    from app.models.match import Partido
    partido = await session.get(Partido, match_id)
    if not partido:
        raise HTTPException(status_code=404, detail="Partido no encontrado")
    
    # Solo recalcular si el partido no está finalizado (o forzar si se desea)
    if partido.estado == "finalizado":
        # Para partidos finalizados, devolver la última guardada
        stmt = (
            sql_select(Historial)
            .where(Historial.id_partido == match_id)
            .order_by(desc(Historial.timestamp))
            .limit(1)
        )
        result = await session.execute(stmt)
        latest = result.scalar_one_or_none()
        if latest:
            return {
                "match_id": match_id,
                "recalculated": False,
                "reason": "Partido finalizado - usando última probabilidad guardada",
                "probabilities": {
                    "prob_local": latest.prob_local,
                    "prob_empate": latest.prob_empate,
                    "prob_visitante": latest.prob_visitante,
                    "timestamp": latest.timestamp.isoformat(),
                }
            }
    
    # Recalcular
    engine = MotorProbabilistico(session)
    probs = await engine.recalculate_and_persist(match_id)
    
    if not probs:
        raise HTTPException(status_code=500, detail="Error calculando probabilidades")
    
    return {
        "match_id": match_id,
        "recalculated": True,
        "probabilities": {
            "prob_local": probs.prob_local,
            "prob_empate": probs.prob_empate,
            "prob_visitante": probs.prob_visitante,
            "lambda_local": probs.lambda_local,
            "lambda_visitante": probs.lambda_visitante,
            "expected_goals_local": probs.expected_goals_local,
            "expected_goals_visitante": probs.expected_goals_visitante,
        }
    }