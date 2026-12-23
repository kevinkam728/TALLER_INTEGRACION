"""Cliente aislado para la Bot API de Telegram.

Nunca se loguea ni se propaga la URL completa que contenga el token del bot.
Todas las respuestas se mapean a DTOs propios; nunca se dicts crudos hacia
capas superiores.
"""

import logging
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org/bot{token}"

_MSG_CONNECTION_ERROR = "Error de conexión con Telegram"
_MSG_INVALID_JSON = "Respuesta inválida de Telegram"
_MSG_CLIENT_NOT_INIT = "TelegramClient no inicializado"
_MSG_TELEGRAM_API_ERROR = "Telegram error: {desc}"


class TelegramUpdateDTO:
    """DTO de una actualización (update) de Telegram."""

    def __init__(self, update_id: int, message_text: str | None, chat_id: str | None):
        self.update_id = update_id
        self.message_text = message_text
        self.chat_id = chat_id


class TelegramSendResultDTO:
    """DTO del resultado de envío de un mensaje."""

    def __init__(self, ok: bool, message_id: int | None = None):
        self.ok = ok
        self.message_id = message_id


class TelegramError(Exception):
    """Error de dominio de la integración con Telegram."""

    def __init__(self, message: str, status_code: int | None = None):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class TelegramClient:
    """Cliente async para la Bot API de Telegram."""

    def __init__(
        self,
        bot_token: str | None = None,
        timeout: float = 10.0,
    ):
        self._bot_token = bot_token or settings.telegram_bot_token
        self._timeout = httpx.Timeout(timeout)
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "TelegramClient":
        self._client = httpx.AsyncClient(timeout=self._timeout)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError(_MSG_CLIENT_NOT_INIT)
        return self._client

    def _api_url(self, method: str) -> str:
        """Construye la URL de un endpoint de la Bot API.

        Se devuelve con el token ofuscado para logs; el token real solo se usa
        en la request HTTP (nunca se loguea).
        """
        token = self._bot_token
        return f"{TELEGRAM_API_BASE.format(token=token)}/{method}"

    def _safe_url_for_log(self, method: str) -> str:
        """URL apta para logs (ofusca el token)."""
        return f"https://api.telegram.org/bot*****/{method}"

    async def _request_json(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Efectúa una request POST a la Bot API y devuelve el JSON parseado."""
        url = self._api_url(method)
        logger.info("telegram.request method=%s url=%s", method, self._safe_url_for_log(method))
        try:
            response = await self.client.post(url, json=payload)
        except httpx.RequestError as exc:
            logger.exception("telegram.request_error method=%s", method)
            raise TelegramError(_MSG_CONNECTION_ERROR) from exc

        try:
            data = response.json()
        except ValueError as exc:
            logger.exception(
                "telegram.invalid_json method=%s status=%s", method, response.status_code
            )
            raise TelegramError(
                _MSG_INVALID_JSON,
                status_code=response.status_code,
            ) from exc

        if not data.get("ok"):
            desc = data.get("description", "error desconocido")
            logger.warning(
                "telegram.api_error method=%s status=%s description=%s",
                method,
                response.status_code,
                desc,
            )
            raise TelegramError(
                _MSG_TELEGRAM_API_ERROR.format(desc=desc),
                status_code=response.status_code,
            )

        return data.get("result", {})

    async def get_updates(self, offset: int | None = None) -> list[TelegramUpdateDTO]:
        """Obtiene actualizaciones pendientes del bot (getUpdates)."""
        payload: dict[str, Any] = {"timeout": 0, "limit": 100, "allowed_updates": ["message"]}
        if offset is not None:
            payload["offset"] = offset

        result = await self._request_json("getUpdates", payload)
        updates: list[TelegramUpdateDTO] = []
        for item in result if isinstance(result, list) else []:
            message = item.get("message") or {}
            text = message.get("text")
            chat = message.get("chat") or {}
            chat_id = str(chat["id"]) if chat.get("id") is not None else None
            updates.append(
                TelegramUpdateDTO(
                    update_id=int(item.get("update_id", 0)),
                    message_text=text,
                    chat_id=chat_id,
                )
            )
        return updates

    async def send_message(
        self,
        chat_id: str,
        text: str,
        parse_mode: str | None = None,
    ) -> TelegramSendResultDTO:
        """Envía un mensaje de texto a un chat de Telegram."""
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if parse_mode:
            payload["parse_mode"] = parse_mode
        result = await self._request_json("sendMessage", payload)
        message_id = result.get("message_id") if isinstance(result, dict) else None
        return TelegramSendResultDTO(ok=True, message_id=message_id)
