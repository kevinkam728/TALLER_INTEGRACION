import json
import asyncio
from typing import Dict, Set, Any
from dataclasses import dataclass, field
from datetime import datetime, timezone

from fastapi import WebSocket, WebSocketDisconnect
import logging

logger = logging.getLogger(__name__)


@dataclass
class ConnectionInfo:
    """Información de una conexión WebSocket."""
    websocket: WebSocket
    subscribed_channels: Set[str] = field(default_factory=set)
    connected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    
    def __hash__(self):
        return id(self)
    
    def __eq__(self, other):
        return id(self) == id(other)


class ConnectionManager:
    """
    Gestor de conexiones WebSocket async seguro para concurrencia.
    Soporta suscripción por canal (match:{id}, live:all).
    """
    
    def __init__(self):
        # channel -> set of ConnectionInfo
        self._channels: Dict[str, Set[ConnectionInfo]] = {}
        # websocket -> ConnectionInfo (para cleanup rápido)
        self._connections: Dict[WebSocket, ConnectionInfo] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, channels: list[str] = None) -> ConnectionInfo:
        """Acepta conexión y suscribe a canales iniciales."""
        await websocket.accept()
        
        info = ConnectionInfo(websocket=websocket)
        if channels:
            info.subscribed_channels.update(channels)
        
        async with self._lock:
            self._connections[websocket] = info
            for channel in info.subscribed_channels:
                if channel not in self._channels:
                    self._channels[channel] = set()
                self._channels[channel].add(info)
        
        logger.info(f"WebSocket conectado. Canales: {info.subscribed_channels}")
        return info

    async def disconnect(self, websocket: WebSocket):
        """Desconecta y limpia todas las suscripciones."""
        async with self._lock:
            info = self._connections.pop(websocket, None)
            if not info:
                return
            
            for channel in info.subscribed_channels:
                if channel in self._channels:
                    self._channels[channel].discard(info)
                    if not self._channels[channel]:
                        del self._channels[channel]
        
        logger.info(f"WebSocket desconectado")

    async def subscribe(self, websocket: WebSocket, channel: str) -> bool:
        """Suscribe una conexión existente a un canal."""
        async with self._lock:
            info = self._connections.get(websocket)
            if not info:
                return False
            
            info.subscribed_channels.add(channel)
            if channel not in self._channels:
                self._channels[channel] = set()
            self._channels[channel].add(info)
            return True

    async def unsubscribe(self, websocket: WebSocket, channel: str) -> bool:
        """Desuscribe una conexión de un canal."""
        async with self._lock:
            info = self._connections.get(websocket)
            if not info:
                return False
            
            info.subscribed_channels.discard(channel)
            if channel in self._channels:
                self._channels[channel].discard(info)
                if not self._channels[channel]:
                    del self._channels[channel]
            return True

    async def broadcast(self, channel: str, message: dict[str, Any], exclude: WebSocket = None):
        """Envía mensaje a todos los suscriptores de un canal."""
        async with self._lock:
            if channel not in self._channels:
                return
            connections = list(self._channels[channel])
        
        # Enviar fuera del lock para no bloquear
        dead_connections = []
        for info in connections:
            if info.websocket == exclude:
                continue
            try:
                await info.websocket.send_json(message)
            except Exception as e:
                logger.warning(f"Error enviando a WebSocket en canal {channel}: {e}")
                dead_connections.append(info.websocket)
        
        # Limpiar conexiones muertas
        for ws in dead_connections:
            await self.disconnect(ws)

    async def send_personal(self, websocket: WebSocket, message: dict[str, Any]):
        """Envía mensaje a una conexión específica."""
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.warning(f"Error enviando mensaje personal: {e}")
            await self.disconnect(websocket)

    def get_channel_subscribers(self, channel: str) -> int:
        """Retorna número de suscriptores en un canal."""
        return len(self._channels.get(channel, set()))

    def get_total_connections(self) -> int:
        """Retorna total de conexiones activas."""
        return len(self._connections)


# Instancia global del manager
ws_manager = ConnectionManager()


# --- Canales estándar ---
def match_channel(match_id: int) -> str:
    """Canal para un partido específico."""
    return f"match:{match_id}"


def live_all_channel() -> str:
    """Canal global de partidos en vivo."""
    return "live:all"


# --- Helpers para mensajes tipados ---
def create_snapshot_message(
    match_data: dict[str, Any],
    probabilities: dict[str, Any] | None,
    events: list[dict[str, Any]],
    estadisticas: list[dict[str, Any]] | None = None,
    alineaciones: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Crea mensaje de snapshot inicial."""
    message: dict[str, Any] = {
        "type": "snapshot",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "match": match_data,
        "probabilities": probabilities,
        "events": events,
    }
    if estadisticas is not None:
        message["estadisticas"] = estadisticas
    if alineaciones is not None:
        message["alineaciones"] = alineaciones
    return message


def create_match_stats_message(
    match_id: int,
    estadisticas: list[dict[str, Any]],
    stats: dict[str, Any] | None = None,
    match_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Crea mensaje de actualización de estadísticas del partido."""
    message: dict[str, Any] = {
        "type": "match_stats",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "match_id": match_id,
        "estadisticas": estadisticas,
    }
    if stats is not None:
        message["stats"] = stats
    if match_data is not None:
        message["match"] = match_data
    return message


def create_match_lineups_message(
    match_id: int,
    alineaciones: dict[str, Any],
    match_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Crea mensaje de actualización de alineaciones del partido."""
    message: dict[str, Any] = {
        "type": "match_lineups",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "match_id": match_id,
        "alineaciones": alineaciones,
    }
    if match_data is not None:
        message["match"] = match_data
    return message


def create_match_update_message(match_data: dict[str, Any]) -> dict[str, Any]:
    """Crea mensaje de actualización de partido (marcador, estado, minuto)."""
    return {
        "type": "match_update",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "match": match_data
    }


def create_match_event_message(event_data: dict[str, Any], match_id: int | None = None) -> dict[str, Any]:
    """Crea mensaje de nuevo evento (gol, tarjeta, cambio, etc.)."""
    message: dict[str, Any] = {
        "type": "match_event",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event_data
    }
    if match_id is not None:
        message["match_id"] = match_id
    return message


def create_probability_update_message(probabilities: dict[str, Any], match_id: int | None = None) -> dict[str, Any]:
    """Crea mensaje de actualización de probabilidades."""
    message: dict[str, Any] = {
        "type": "probability_update",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "probabilities": probabilities
    }
    if match_id is not None:
        message["match_id"] = match_id
    return message


def create_live_summary_message(matches: list[dict[str, Any]]) -> dict[str, Any]:
    """Crea mensaje de resumen global de partidos en vivo."""
    return {
        "type": "live_summary",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "matches": matches
    }