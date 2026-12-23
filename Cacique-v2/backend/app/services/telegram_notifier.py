"""Notificador de alertas automáticas de partidos por Telegram."""

import asyncio
import logging
from dataclasses import dataclass

from app.core.config import settings
from app.integrations.telegram.client import TelegramClient, TelegramError
from app.repositories.match import PartidoRepository
from app.repositories.notification import CANAL_TELEGRAM, NotificationRepository
from app.repositories.user import UsuarioEquipoSubRepository
from app.services.telegram_messages import construir_mensaje
from app.services.telegram_recipients import (
    agrupar_destinatarios,
    ids_equipos,
    permite_alerta,
)
from app.services.telegram_transitions import MatchTransition, es_partido_simulado

logger = logging.getLogger(__name__)

MAX_CONCURRENT_SENDS = 5
HTTP_FORBIDDEN = 403

__all__ = ["EnvioPendiente", "MAX_CONCURRENT_SENDS", "NotificadorTelegram", "permite_alerta"]


@dataclass(frozen=True)
class EnvioPendiente:
    id_usuario: int
    id_partido: int
    clave_evento: str
    chat_id: str
    texto: str


def _safe_error(exc: Exception) -> str:
    """Resumen de error sanitizado (nunca incluye token ni URL completa)."""
    if isinstance(exc, TelegramError):
        detalle = f"TelegramError(status={exc.status_code}): {exc.message}"
    else:
        detalle = type(exc).__name__
    token = (settings.telegram_bot_token or "").strip()
    if token:
        detalle = detalle.replace(token, "***")
    return detalle


class NotificadorTelegram:
    """Resuelve destinatarios, evita duplicados y envía alertas por Telegram."""

    def __init__(self, session_factory, client_factory=TelegramClient):
        self.session_factory = session_factory
        self.client_factory = client_factory

    async def _resolver_envios(self, transicion: MatchTransition) -> list[EnvioPendiente]:
        async with self.session_factory() as session:
            partido = await PartidoRepository(session).get_with_details(transicion.id_partido)
            if partido is None or es_partido_simulado(partido.espn_id):
                logger.debug(
                    "telegram.omitida partido=%s evento=%s motivo=sin_partido_o_simulado",
                    transicion.id_partido,
                    transicion.clave_evento,
                )
                return []
            local_id, visitante_id = ids_equipos(partido)
            if local_id is None or visitante_id is None:
                logger.debug(
                    "telegram.transicion_omitida partido=%s evento=%s motivo=sin_equipos",
                    transicion.id_partido,
                    transicion.clave_evento,
                )
                return []
            subs = await UsuarioEquipoSubRepository(session).get_by_equipos_with_usuarios(
                [local_id, visitante_id]
            )
            agrupados = agrupar_destinatarios(subs, transicion.tipo_evento)
            destinatarios = [
                (uid, chat_id)
                for uid, (chat_id, permitido) in sorted(agrupados.items())
                if permitido and chat_id
            ]
            if not destinatarios:
                logger.debug(
                    "telegram.transicion_omitida partido=%s evento=%s motivo=sin_destinatarios",
                    transicion.id_partido,
                    transicion.clave_evento,
                )
                return []
            texto = construir_mensaje(partido, transicion)
            notif_repo = NotificationRepository(session)
            envios: list[EnvioPendiente] = []
            dedup = 0
            sin_chat = 0
            no_permitido = 0
            for id_usuario, (chat_id, permitido) in sorted(agrupados.items()):
                if not permitido:
                    no_permitido += 1
                    continue
                if not chat_id:
                    sin_chat += 1
                    continue
                if await notif_repo.exists(
                    id_usuario, transicion.id_partido, transicion.clave_evento, CANAL_TELEGRAM
                ):
                    dedup += 1
                    continue
                envios.append(
                    EnvioPendiente(
                        id_usuario=id_usuario,
                        id_partido=transicion.id_partido,
                        clave_evento=transicion.clave_evento,
                        chat_id=chat_id,
                        texto=texto,
                    )
                )
            logger.debug(
                "telegram.resuelta partido=%s tipo=%s enviados=%s dedup=%s sin_chat=%s no_perm=%s",
                transicion.id_partido,
                transicion.tipo_evento,
                len(envios),
                dedup,
                sin_chat,
                no_permitido,
            )
            return envios

    async def _enviar_uno(
        self, envio: EnvioPendiente, semaphore: asyncio.Semaphore, stats: dict[str, int]
    ) -> None:
        async with semaphore:
            try:
                async with self.client_factory() as client:
                    await client.send_message(envio.chat_id, envio.texto, parse_mode="HTML")
            except Exception as exc:  # noqa: BLE001 - aislamiento total por destinatario
                stats["errores"] += 1
                status = getattr(exc, "status_code", None)
                if status == HTTP_FORBIDDEN:
                    logger.warning(
                        "telegram.alert_chat_blocked usuario=%s partido=%s evento=%s status=403",
                        envio.id_usuario,
                        envio.id_partido,
                        envio.clave_evento,
                    )
                else:
                    logger.warning(
                        "telegram.alert_send_failed usuario=%s partido=%s evento=%s "
                        "status=%s error=%s",
                        envio.id_usuario,
                        envio.id_partido,
                        envio.clave_evento,
                        status,
                        _safe_error(exc),
                    )
                return

            try:
                async with self.session_factory() as session:
                    await NotificationRepository(session).register(
                        envio.id_usuario, envio.id_partido, envio.clave_evento, CANAL_TELEGRAM
                    )
                    await session.commit()
            except Exception as exc:  # noqa: BLE001 - no tumbar el envío por dedup
                logger.warning(
                    "telegram.alert_dedup_store_failed usuario=%s partido=%s evento=%s error=%s",
                    envio.id_usuario,
                    envio.id_partido,
                    envio.clave_evento,
                    _safe_error(exc),
                )
            stats["enviadas"] += 1

    async def notify_transitions(self, transitions: list[MatchTransition]) -> dict[str, int]:
        """Envía alertas para transiciones reales; nunca propaga errores de envío."""
        stats = {"enviadas": 0, "errores": 0, "omitidas": 0, "sin_destinatarios": 0}
        if not settings.telegram_alerts_enabled:
            logger.warning("telegram.alerts_desactivadas flag=false")
            return stats
        if not (settings.telegram_bot_token or "").strip():
            logger.warning("telegram.alerts_desactivadas token_vacio")
            return stats

        validas = [
            t
            for t in transitions
            if (t.espn_id is None or not es_partido_simulado(t.espn_id))
            and t.tipo_evento != "desconocido"
        ]
        tipos_entrada: dict[str, int] = {}
        for t in validas:
            tipos_entrada[t.tipo_evento] = tipos_entrada.get(t.tipo_evento, 0) + 1
        logger.info(
            "telegram.transiciones_entradas tipos=%s total=%s",
            tipos_entrada,
            len(validas),
        )
        pendientes: list[EnvioPendiente] = []
        vistos: set[tuple[int, int, str]] = set()
        for transicion in validas:
            try:
                envios = await self._resolver_envios(transicion)
            except Exception as exc:  # noqa: BLE001 - un error de BD no corta el resto
                stats["errores"] += 1
                logger.warning(
                    "telegram.alert_resolve_failed partido=%s evento=%s error=%s",
                    transicion.id_partido,
                    transicion.clave_evento,
                    _safe_error(exc),
                )
                continue
            if not envios:
                stats["sin_destinatarios"] += 1
                logger.warning(
                    "telegram.sin_destinatarios partido=%s evento=%s",
                    transicion.id_partido,
                    transicion.clave_evento,
                )
                continue
            for envio in envios:
                clave = (envio.id_usuario, envio.id_partido, envio.clave_evento)
                if clave in vistos:
                    stats["omitidas"] += 1
                    continue
                vistos.add(clave)
                pendientes.append(envio)

        if not pendientes:
            logger.info(
                "telegram.alerts_procesadas enviadas=%s errores=%s omitidas=%s "
                "sin_destinatarios=%s",
                stats["enviadas"],
                stats["errores"],
                stats["omitidas"],
                stats["sin_destinatarios"],
            )
            return stats

        semaphore = asyncio.Semaphore(MAX_CONCURRENT_SENDS)
        resultados = await asyncio.gather(
            *(self._enviar_uno(envio, semaphore, stats) for envio in pendientes),
            return_exceptions=True,
        )
        for resultado in resultados:
            if isinstance(resultado, Exception):
                stats["errores"] += 1
                logger.warning("telegram.alert_unexpected_error error=%s", _safe_error(resultado))

        logger.info(
            "telegram.alerts_procesadas enviadas=%s errores=%s omitidas=%s " "sin_destinatarios=%s",
            stats["enviadas"],
            stats["errores"],
            stats["omitidas"],
            stats["sin_destinatarios"],
        )
        return stats
