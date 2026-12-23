"""Servicio de vinculación y notificaciones de Telegram.

Coordina el cliente de Telegram, los tokens de vinculación y la persistencia
del chat_id en la tabla ``usuario`` (y sus suscripciones ``usuario_equipo_sub``).
"""

import logging

from app.core.config import settings
from app.core.exceptions import ConflictError, ExternalAPIError, NotFoundError
from app.integrations.telegram.client import TelegramClient, TelegramError, TelegramUpdateDTO
from app.integrations.telegram.link_token import (
    deep_link_telegram,
    generar_link_token,
    validar_link_token,
)
from app.repositories.user import UsuarioRepository
from app.services.favorites_service import FavoritesService

logger = logging.getLogger(__name__)

MENSAJE_BIENVENIDA = (
    "¡Cuenta de Cacique vinculada! Ya podés recibir alertas de tus equipos favoritos."
)
MENSAJE_PRUEBA = "Alerta de prueba de Cacique: tus notificaciones están funcionando."

_TOKEN_PARTES_ESPERADAS = 2
MSG_NO_START_AUN = (
    "Todavía no recibimos tu mensaje /start en el bot. " "Abrí el enlace generado y enviá /start."
)
MSG_NO_VINCULADO = "No tenés tu cuenta de Telegram vinculada"


class TelegramService:
    """Lógica de negocio para vinculación y envío de notificaciones de Telegram."""

    def __init__(self, session, usuario_repo: UsuarioRepository | None = None):
        self.session = session
        self.usuario_repo = usuario_repo or UsuarioRepository(session)

    def _requiere_bot_configurado(self) -> None:
        """Lanza ExternalAPIError si el bot de Telegram no está configurado."""
        if not settings.telegram_bot_token or not settings.telegram_bot_username:
            raise ExternalAPIError(
                "telegram",
                "El bot de Telegram no está configurado en el servidor",
            )

    async def generar_deep_link(self, id_usuario: int) -> dict:
        """Genera el deep link de vinculación para un usuario."""
        self._requiere_bot_configurado()
        token = generar_link_token(id_usuario)
        link = deep_link_telegram(settings.telegram_bot_username, token)
        from datetime import datetime, timedelta, timezone

        expira_en = datetime.now(timezone.utc) + timedelta(seconds=15 * 60)
        return {
            "deep_link": link,
            "bot_username": settings.telegram_bot_username,
            "expires_at": expira_en.isoformat(),
        }

    async def verificar_vinculacion(self, id_usuario: int) -> dict:
        """Consulta getUpdates buscando un /start <token> válido para el usuario.

        Si encuentra el token válido y vigente, persiste la vinculación
        (chat_id en usuario + suscripciones), envía el mensaje de bienvenida y
        devuelve { vinculado: True, ... }.

        Si no encuentra el mensaje aún, devuelve { vinculado: False, mensaje: ... }
        (no es error).
        """
        self._requiere_bot_configurado()

        service = FavoritesService(self.session)

        try:
            async with TelegramClient() as client:
                updates: list[TelegramUpdateDTO] = await client.get_updates()
        except TelegramError as exc:
            raise ExternalAPIError("telegram", str(exc), status_code=exc.status_code) from exc

        # Recorrer del más reciente al más antiguo (Telegram devuelve
        # update_id ascendente; el último es el más reciente).
        for update in reversed(updates):
            texto = update.message_text or ""
            if not texto.startswith("/start"):
                continue
            # Aceptar tanto "/start <token>" como "/start@CaciqueFutBot <token>".
            comando = texto.split(maxsplit=1)[0]
            if "@" in comando:
                comando = comando.split("@", 1)[0]
            if comando != "/start":
                continue
            partes = texto.split(maxsplit=1)
            if len(partes) != _TOKEN_PARTES_ESPERADAS:
                continue
            token = partes[1].strip()
            id_usuario_token = validar_link_token(token)
            if id_usuario_token is None or id_usuario_token != id_usuario:
                continue

            # Token válido y pertenece al usuario actual -> vincular
            chat_id = update.chat_id
            if not chat_id:
                continue

            await service.vincular_telegram_usuario(id_usuario, chat_id)

            # Enviar mensaje de bienvenida (no bloqueante si falla)
            try:
                async with TelegramClient() as c_welcome:
                    await c_welcome.send_message(chat_id, MENSAJE_BIENVENIDA)
            except TelegramError:
                logger.warning(
                    "telegram.welcome_send_failed usuario=%s chat_id=%s",
                    id_usuario,
                    chat_id,
                )

            logger.info("telegram.vinculado_ok usuario=%s chat_id=%s", id_usuario, chat_id)
            return {
                "vinculado": True,
                "chat_id_telegram": chat_id,
                "mensaje": "Cuenta vinculada correctamente.",
            }

        # No se encontró el mensaje /start aún
        logger.info("telegram.verificar_sin_mensaje usuario=%s", id_usuario)
        return {
            "vinculado": False,
            "mensaje": MSG_NO_START_AUN,
        }

    async def enviar_prueba(self, id_usuario: int) -> dict:
        """Envía un mensaje de prueba si el usuario está vinculado."""
        usuario = await self.usuario_repo.get(id_usuario)
        if usuario is None:
            raise NotFoundError("Usuario", id_usuario)

        chat_id = (usuario.chat_id_telegram or "").strip() or None
        if not chat_id:
            raise ConflictError(MSG_NO_VINCULADO)

        self._requiere_bot_configurado()

        try:
            async with TelegramClient() as client:
                await client.send_message(chat_id, MENSAJE_PRUEBA)
        except TelegramError as exc:
            raise ExternalAPIError("telegram", str(exc), status_code=exc.status_code) from exc

        logger.info("telegram.prueba_enviada usuario=%s chat_id=%s", id_usuario, chat_id)
        return {
            "enviado": True,
            "chat_id_telegram": chat_id,
            "mensaje": "Notificación de prueba enviada.",
        }

    async def desvincular(self, id_usuario: int) -> dict:
        """Desvincula la cuenta de Telegram del usuario."""
        service = FavoritesService(self.session)
        await service.desvincular_telegram_usuario(id_usuario)

        logger.info("telegram.desvinculado usuario=%s", id_usuario)
        return {
            "vinculado": False,
            "chat_id_telegram": None,
            "mensaje": "Cuenta desvinculada correctamente.",
        }
