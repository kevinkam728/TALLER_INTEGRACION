import asyncio
from typing import Any
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select as sql_select
from sqlalchemy.orm import selectinload

from app.core.database import get_async_session
from app.core.ws_manager import (
    ws_manager,
    match_channel,
    live_all_channel,
    create_snapshot_message,
    create_match_update_message,
    create_match_event_message,
    create_probability_update_message,
    create_match_stats_message,
    create_match_lineups_message,
)
from app.models.match import Partido, Juega
from app.models.event import Evento
from app.models.historial import Historial
from app.services.probability_engine import MotorProbabilistico

router = APIRouter(prefix="/ws", tags=["websocket"])


@router.websocket("/matches/{match_id}")
async def ws_match_detail(
    websocket: WebSocket,
    match_id: int,
    session: AsyncSession = Depends(get_async_session),
):
    """
    WebSocket para un partido específico.
    Envía snapshot inicial y actualizaciones en tiempo real.
    Canales: match:{match_id}, live:all
    """
    channels = [match_channel(match_id), live_all_channel()]
    await ws_manager.connect(websocket, channels)
    
    try:
        # Enviar snapshot inicial
        snapshot = await _build_match_snapshot(session, match_id)
        if snapshot:
            await ws_manager.send_personal(websocket, create_snapshot_message(**snapshot))
        
        # Mantener conexión viva y escuchar mensajes del cliente (ping/pong)
        while True:
            try:
                # Esperar mensaje del cliente (timeout para detectar desconexión)
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                # Echo para keepalive o procesar comandos
                if msg == "ping":
                    await ws_manager.send_personal(websocket, {"type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})
            except asyncio.TimeoutError:
                # Enviar ping para mantener conexión
                await ws_manager.send_personal(websocket, {"type": "ping", "timestamp": datetime.now(timezone.utc).isoformat()})
            except WebSocketDisconnect:
                break
            except Exception:
                break
                
    except WebSocketDisconnect:
        pass
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Error en WS match:{match_id}: {e}")
    finally:
        await ws_manager.disconnect(websocket)


@router.websocket("/live")
async def ws_live_all(
    websocket: WebSocket,
    session: AsyncSession = Depends(get_async_session),
):
    """
    WebSocket para resumen global de partidos en vivo.
    Canal: live:all
    """
    channels = [live_all_channel()]
    await ws_manager.connect(websocket, channels)
    
    try:
        # Enviar snapshot inicial de todos los partidos en vivo
        live_matches = await _get_live_matches_summary(session)
        await ws_manager.send_personal(websocket, {
            "type": "live_snapshot",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "matches": live_matches
        })
        
        # Mantener conexión
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                if msg == "ping":
                    await ws_manager.send_personal(websocket, {"type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})
            except asyncio.TimeoutError:
                await ws_manager.send_personal(websocket, {"type": "ping", "timestamp": datetime.now(timezone.utc).isoformat()})
            except WebSocketDisconnect:
                break
            except Exception:
                break
                
    except WebSocketDisconnect:
        pass
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Error en WS live:all: {e}")
    finally:
        await ws_manager.disconnect(websocket)


# --- Funciones auxiliares ---

async def _build_match_snapshot(
    session: AsyncSession, 
    match_id: int
) -> dict[str, Any] | None:
    """Construye snapshot completo de un partido para WebSocket."""
    from sqlalchemy import select as sql_select
    from sqlalchemy.orm import selectinload
    
    # Partido con relaciones (todo eager-loaded para evitar lazy-loading async)
    stmt = (
        sql_select(Partido)
        .options(
            selectinload(Partido.juega).selectinload(Juega.equipo),
            selectinload(Partido.competicion),
            selectinload(Partido.eventos),
            selectinload(Partido.historial),
        )
        .where(Partido.id_partido == match_id)
    )
    result = await session.execute(stmt)
    partido = result.scalar_one_or_none()
    
    if not partido:
        return None
    
    # Datos de equipos
    juega_list = []
    for j in partido.juega:
        eq = j.equipo
        juega_list.append({
            "id_equipo": j.id_equipo,
            "tipo": j.tipo,
            "equipo": {
                "id_equipo": eq.id_equipo,
                "espn_id": eq.espn_id,
                "nombre": eq.nombre,
                "escudo_url": eq.escudo_url,
                "pais": eq.pais,
            }
        })
    
    # Eventos
    events = []
    for e in sorted(partido.eventos, key=lambda x: x.nro_evento):
        events.append({
            "nro_evento": e.nro_evento,
            "espn_event_key": e.espn_event_key,
            "tipo": e.tipo,
            "descripcion": e.descripcion,
            "minuto": e.minuto,
            "origen": e.origen,
            "fecha_registro": e.fecha_registro.isoformat() if e.fecha_registro else None
        })
    
    # Última probabilidad
    probabilities = None
    if partido.historial:
        latest = max(partido.historial, key=lambda x: x.timestamp)
        probabilities = {
            "prob_local": latest.prob_local,
            "prob_empate": latest.prob_empate,
            "prob_visitante": latest.prob_visitante,
            "timestamp": latest.timestamp.isoformat()
        }

    competicion = None
    if partido.competicion:
        comp = partido.competicion
        competicion = {
            "id_competicion": comp.id_competicion,
            "espn_slug": comp.espn_slug,
            "nombre": comp.nombre,
            "temporada": comp.temporada,
            "pais": comp.pais,
            "logo_url": comp.logo_url,
        }
    
    # Estadísticas y alineaciones persistidas en detalles_avanzados
    from app.services.match_detail_service import MatchDetailService

    id_local = next((j["id_equipo"] for j in juega_list if j["tipo"] == "local"), None)
    id_visitante = next((j["id_equipo"] for j in juega_list if j["tipo"] == "visitante"), None)
    estadisticas = [
        stat.model_dump(mode="json")
        for stat in MatchDetailService._map_estadisticas(
            partido.detalles_avanzados, id_local, id_visitante
        )
    ]
    alineaciones = {
        lado: lineup.model_dump(mode="json")
        for lado, lineup in MatchDetailService._map_alineaciones(
            partido.detalles_avanzados, id_local, id_visitante
        ).items()
    }

    return {
        "match_data": {
            "id_partido": partido.id_partido,
            "id_competicion": partido.id_competicion,
            "espn_id": partido.espn_id,
            "hora_inicio": partido.hora_inicio.isoformat() if partido.hora_inicio else None,
            "estado": partido.estado,
            "resultado_local": partido.resultado_local,
            "resultado_visitante": partido.resultado_visitante,
            "minuto_juego": partido.minuto_juego,
            "arbitro": partido.arbitro,
            "jornada": partido.jornada,
            "juega": juega_list,
            "competicion": competicion,
        },
        "probabilities": probabilities,
        "events": events,
        "estadisticas": estadisticas,
        "alineaciones": alineaciones,
    }


async def _get_live_matches_summary(session: AsyncSession) -> list[dict[str, Any]]:
    """Obtiene resumen de todos los partidos en vivo."""
    from sqlalchemy import select as sql_select, or_
    
    stmt = (
        sql_select(Partido)
        .options(
            selectinload(Partido.juega).selectinload(Juega.equipo),
            selectinload(Partido.competicion),
            selectinload(Partido.historial),
        )
        .where(or_(
            Partido.estado == "en_juego",
            Partido.estado == "medio_tiempo"
        ))
        .order_by(Partido.hora_inicio)
    )
    result = await session.execute(stmt)
    partidos = list(result.scalars().all())
    
    matches = []
    for p in partidos:
        juega_list = []
        for j in p.juega:
            eq = j.equipo
            juega_list.append({
                "id_equipo": j.id_equipo,
                "tipo": j.tipo,
                "equipo": {
                    "id_equipo": eq.id_equipo,
                    "espn_id": eq.espn_id,
                    "nombre": eq.nombre,
                    "escudo_url": eq.escudo_url,
                    "pais": eq.pais,
                }
            })
        
        # Última probabilidad si existe
        probs = None
        if p.historial:
            latest = max(p.historial, key=lambda x: x.timestamp)
            probs = {
                "prob_local": latest.prob_local,
                "prob_empate": latest.prob_empate,
                "prob_visitante": latest.prob_visitante,
            }
        
        competicion = None
        if p.competicion:
            comp = p.competicion
            competicion = {
                "id_competicion": comp.id_competicion,
                "espn_slug": comp.espn_slug,
                "nombre": comp.nombre,
                "temporada": comp.temporada,
                "pais": comp.pais,
                "logo_url": comp.logo_url,
            }

        matches.append({
            "id_partido": p.id_partido,
            "id_competicion": p.id_competicion,
            "espn_id": p.espn_id,
            "hora_inicio": p.hora_inicio.isoformat() if p.hora_inicio else None,
            "estado": p.estado,
            "resultado_local": p.resultado_local,
            "resultado_visitante": p.resultado_visitante,
            "minuto_juego": p.minuto_juego,
            "arbitro": p.arbitro,
            "jornada": p.jornada,
            "juega": juega_list,
            "competicion": competicion,
            "probabilities": probs
        })
    
    return matches


# --- Funciones para notificar desde servicios ---

async def notify_match_update(session: AsyncSession, match_id: int, match_data: dict[str, Any]):
    """Notifica actualización de partido (marcador, estado, minuto)."""
    message = create_match_update_message(match_data)
    await ws_manager.broadcast(match_channel(match_id), message)
    await ws_manager.broadcast(live_all_channel(), message)


async def notify_match_event(session: AsyncSession, match_id: int, event_data: dict[str, Any]):
    """Notifica nuevo evento (gol, tarjeta, cambio)."""
    message = create_match_event_message(event_data, match_id=match_id)
    await ws_manager.broadcast(match_channel(match_id), message)
    await ws_manager.broadcast(live_all_channel(), message)


async def notify_probability_update(session: AsyncSession, match_id: int, probabilities: dict[str, Any]):
    """Notifica actualización de probabilidades."""
    message = create_probability_update_message(probabilities, match_id=match_id)
    await ws_manager.broadcast(match_channel(match_id), message)
    await ws_manager.broadcast(live_all_channel(), message)


async def notify_match_stats(
    session: AsyncSession,
    match_id: int,
    estadisticas: list[dict[str, Any]],
    stats: dict[str, Any] | None = None,
    match_data: dict[str, Any] | None = None,
):
    """Notifica actualización de estadísticas del partido."""
    message = create_match_stats_message(
        match_id, estadisticas, stats=stats, match_data=match_data
    )
    await ws_manager.broadcast(match_channel(match_id), message)
    await ws_manager.broadcast(live_all_channel(), message)


async def notify_match_lineups(
    session: AsyncSession,
    match_id: int,
    alineaciones: dict[str, Any],
    match_data: dict[str, Any] | None = None,
):
    """Notifica actualización de alineaciones del partido."""
    message = create_match_lineups_message(match_id, alineaciones, match_data=match_data)
    await ws_manager.broadcast(match_channel(match_id), message)
    await ws_manager.broadcast(live_all_channel(), message)


async def broadcast_live_summary(session: AsyncSession):
    """Emite resumen global de partidos en vivo."""
    live_matches = await _get_live_matches_summary(session)
    message = {
        "type": "live_summary",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "matches": live_matches
    }
    await ws_manager.broadcast(live_all_channel(), message)