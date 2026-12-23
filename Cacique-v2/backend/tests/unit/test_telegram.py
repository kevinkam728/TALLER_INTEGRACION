"""Tests unitarios para Telegram (sin llamar a la API real ni leer .env)."""

import re
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.exceptions import ConflictError, ExternalAPIError
from app.integrations.telegram.client import TelegramClient, TelegramError
from app.integrations.telegram.link_token import (
    deep_link_telegram,
    generar_link_token,
    validar_link_token,
)
from app.services.telegram_service import (
    MSG_NO_START_AUN,
    MSG_NO_VINCULADO,
    TelegramService,
)

# Token HMAC


def test_generar_link_token_longitud_maxima_64():
    """El token generado nunca excede 64 caracteres (límite de start= de Telegram)."""
    token = generar_link_token(1)
    assert len(token) <= 64
    # Solo caracteres permitidos por Telegram en start= ([A-Za-z0-9_-]), sin '.'
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,64}", token) is not None


def test_generar_link_token_valido_y_decodable():
    """Un token válido se valida y devuelve el id_usuario correcto."""
    token = generar_link_token(42)
    assert validar_link_token(token) == 42


def test_token_manipulado_no_es_valido():
    """Un token con la firma manipulada no se valida."""
    token = generar_link_token(7)
    partes = token.split("_")
    partes[2] = "firmamanipulada0000000000000000"
    token_manipulado = "_".join(partes)
    assert validar_link_token(token_manipulado) is None


def test_token_expirado_no_es_valido():
    """Un token con exp en el pasado no se valida."""
    from app.integrations.telegram import link_token

    original = link_token.LINK_TOKEN_TTL_SECONDS
    link_token.LINK_TOKEN_TTL_SECONDS = -1  # expira inmediatamente
    try:
        token = generar_link_token(3)
        assert validar_link_token(token) is None
    finally:
        link_token.LINK_TOKEN_TTL_SECONDS = original


def test_token_de_otro_usuario_no_coincide():
    """El token generado para un id_usuario no se valida para otro distinto."""
    token = generar_link_token(1)
    # validar_link_token solo devuelve el id_usuario embebido; el servicio
    # comprueba que coincida con el usuario actual.
    assert validar_link_token(token) == 1
    assert validar_link_token(token) != 2


def test_deep_link_formato():
    """El deep link usa el username del bot y el token como start=."""
    link = deep_link_telegram("CaciqueFutBot", "abc123")
    assert link == "https://t.me/CaciqueFutBot?start=abc123"


def test_deep_link_sin_arroba():
    deep = deep_link_telegram("@CaciqueFutBot", "tok")
    assert "@" not in deep
    assert deep == "https://t.me/CaciqueFutBot?start=tok"


@pytest.mark.asyncio
async def test_generar_deep_link_bot_no_configurado():
    """Si el bot no está configurado, genera ExternalAPIError (-> 503 en routes)."""
    import app.services.telegram_service as ts_module

    original_token = ts_module.settings.telegram_bot_token
    original_username = ts_module.settings.telegram_bot_username
    ts_module.settings.telegram_bot_token = ""
    ts_module.settings.telegram_bot_username = ""
    try:
        svc = TelegramService(session=MagicMock())
        with pytest.raises(ExternalAPIError) as exc:
            await svc.generar_deep_link(id_usuario=1)
        assert "no está configurado" in str(exc.value)
    finally:
        ts_module.settings.telegram_bot_token = original_token
        ts_module.settings.telegram_bot_username = original_username


@pytest.mark.asyncio
async def test_generar_deep_link_exitoso():
    """Devuelve deep_link, bot_username y expires_at."""
    import app.services.telegram_service as ts_module

    original_token = ts_module.settings.telegram_bot_token
    original_username = ts_module.settings.telegram_bot_username
    ts_module.settings.telegram_bot_token = "123:TOKEN"
    ts_module.settings.telegram_bot_username = "CaciqueFutBot"
    try:
        svc = TelegramService(session=MagicMock())
        data = await svc.generar_deep_link(id_usuario=5)
        assert data["bot_username"] == "CaciqueFutBot"
        assert data["deep_link"].startswith("https://t.me/CaciqueFutBot?start=")
        assert "expires_at" in data
        # El expires_at debe ser futuro (aprox 15 min)
        expira = datetime.fromisoformat(data["expires_at"])
        ahora = datetime.now(UTC)
        assert ahora < expira <= ahora + timedelta(minutes=16)
    finally:
        ts_module.settings.telegram_bot_token = original_token
        ts_module.settings.telegram_bot_username = original_username


def _armar_service_con_usuario(chat_id_telegram=None):
    usuario = MagicMock()
    usuario.chat_id_telegram = chat_id_telegram
    usuario_repo = MagicMock()
    usuario_repo.get = AsyncMock(return_value=usuario)
    session = MagicMock()
    return session, usuario_repo, usuario


@pytest.mark.asyncio
async def test_verificar_vinculacion_exito_encontrando_start():
    """Encuentra /start <token> válido, vincula y envía bienvenida."""
    import app.services.telegram_service as ts_module

    original_token = ts_module.settings.telegram_bot_token
    original_username = ts_module.settings.telegram_bot_username
    ts_module.settings.telegram_bot_token = "123:TOKEN"
    ts_module.settings.telegram_bot_username = "CaciqueFutBot"
    try:
        session, usuario_repo, usuario = _armar_service_con_usuario()
        token = generar_link_token(9)

        update_dto = MagicMock()
        update_dto.message_text = f"/start {token}"
        update_dto.chat_id = "100200300"

        client_mock = MagicMock()
        client_mock.__aenter__.return_value = client_mock
        client_mock.get_updates = AsyncMock(return_value=[update_dto])
        client_mock.send_message = AsyncMock()

        favorites_mock = MagicMock()
        favorites_mock.vincular_telegram_usuario = AsyncMock()

        with (
            patch.object(ts_module, "TelegramClient", return_value=client_mock),
            patch.object(ts_module, "FavoritesService", return_value=favorites_mock),
        ):
            svc = TelegramService(session=session, usuario_repo=usuario_repo)
            resultado = await svc.verificar_vinculacion(id_usuario=9)

        assert resultado["vinculado"] is True
        assert resultado["chat_id_telegram"] == "100200300"
        favorites_mock.vincular_telegram_usuario.assert_awaited_once_with(9, "100200300")
        # Se envió bienvenida
        client_mock.send_message.assert_awaited()
        args, _ = client_mock.send_message.call_args
        assert args[0] == "100200300"
        assert "vinculada" in args[1]
    finally:
        ts_module.settings.telegram_bot_token = original_token
        ts_module.settings.telegram_bot_username = original_username


@pytest.mark.asyncio
async def test_verificar_vinculacion_sin_mensaje_todavia():
    """Si no llegó /start, devuelve vinculado=False con 200 (no error)."""
    import app.services.telegram_service as ts_module

    original_token = ts_module.settings.telegram_bot_token
    original_username = ts_module.settings.telegram_bot_username
    ts_module.settings.telegram_bot_token = "123:TOKEN"
    ts_module.settings.telegram_bot_username = "CaciqueFutBot"
    try:
        session, usuario_repo, usuario = _armar_service_con_usuario()

        client_mock = MagicMock()
        client_mock.get_updates = AsyncMock(return_value=[])

        with patch.object(ts_module, "TelegramClient", return_value=client_mock):
            svc = TelegramService(session=session, usuario_repo=usuario_repo)
            resultado = await svc.verificar_vinculacion(id_usuario=9)

        assert resultado["vinculado"] is False
        assert resultado["mensaje"] == MSG_NO_START_AUN
    finally:
        ts_module.settings.telegram_bot_token = original_token
        ts_module.settings.telegram_bot_username = original_username


@pytest.mark.asyncio
async def test_verificar_vinculacion_token_de_otro_usuario():
    """Un /start con token de otro usuario no vincula."""
    import app.services.telegram_service as ts_module

    original_token = ts_module.settings.telegram_bot_token
    original_username = ts_module.settings.telegram_bot_username
    ts_module.settings.telegram_bot_token = "123:TOKEN"
    ts_module.settings.telegram_bot_username = "CaciqueFutBot"
    try:
        session, usuario_repo, usuario = _armar_service_con_usuario()
        token = generar_link_token(99)  # otro usuario

        update_dto = MagicMock()
        update_dto.message_text = f"/start {token}"
        update_dto.chat_id = "100200300"

        client_mock = MagicMock()
        client_mock.get_updates = AsyncMock(return_value=[update_dto])

        with patch.object(ts_module, "TelegramClient", return_value=client_mock):
            svc = TelegramService(session=session, usuario_repo=usuario_repo)
            resultado = await svc.verificar_vinculacion(id_usuario=9)

        assert resultado["vinculado"] is False
        assert resultado["mensaje"] == MSG_NO_START_AUN
    finally:
        ts_module.settings.telegram_bot_token = original_token
        ts_module.settings.telegram_bot_username = original_username


@pytest.mark.asyncio
async def test_verificar_vinculacion_con_mencion_de_bot():
    """Debe aceptar '/start@CaciqueFutBot <token>' y vincular."""
    import app.services.telegram_service as ts_module

    original_token = ts_module.settings.telegram_bot_token
    original_username = ts_module.settings.telegram_bot_username
    ts_module.settings.telegram_bot_token = "123:TOKEN"
    ts_module.settings.telegram_bot_username = "CaciqueFutBot"
    try:
        session, usuario_repo, usuario = _armar_service_con_usuario()
        token = generar_link_token(9)

        update_dto = MagicMock()
        update_dto.message_text = f"/start@CaciqueFutBot {token}"
        update_dto.chat_id = "100200300"

        client_mock = MagicMock()
        client_mock.__aenter__.return_value = client_mock
        client_mock.get_updates = AsyncMock(return_value=[update_dto])
        client_mock.send_message = AsyncMock()

        favorites_mock = MagicMock()
        favorites_mock.vincular_telegram_usuario = AsyncMock()

        with (
            patch.object(ts_module, "TelegramClient", return_value=client_mock),
            patch.object(ts_module, "FavoritesService", return_value=favorites_mock),
        ):
            svc = TelegramService(session=session, usuario_repo=usuario_repo)
            resultado = await svc.verificar_vinculacion(id_usuario=9)

        assert resultado["vinculado"] is True
        assert resultado["chat_id_telegram"] == "100200300"
        favorites_mock.vincular_telegram_usuario.assert_awaited_once_with(9, "100200300")
    finally:
        ts_module.settings.telegram_bot_token = original_token
        ts_module.settings.telegram_bot_username = original_username


@pytest.mark.asyncio
async def test_verificar_vinculacion_start_sin_payload():
    """Un '/start' sin token no debe vincular (devuelve vinculado=False, 200)."""
    import app.services.telegram_service as ts_module

    original_token = ts_module.settings.telegram_bot_token
    original_username = ts_module.settings.telegram_bot_username
    ts_module.settings.telegram_bot_token = "123:TOKEN"
    ts_module.settings.telegram_bot_username = "CaciqueFutBot"
    try:
        session, usuario_repo, usuario = _armar_service_con_usuario()

        update_dto = MagicMock()
        update_dto.message_text = "/start"
        update_dto.chat_id = "100200300"

        client_mock = MagicMock()
        client_mock.__aenter__.return_value = client_mock
        client_mock.get_updates = AsyncMock(return_value=[update_dto])

        with patch.object(ts_module, "TelegramClient", return_value=client_mock):
            svc = TelegramService(session=session, usuario_repo=usuario_repo)
            resultado = await svc.verificar_vinculacion(id_usuario=9)

        assert resultado["vinculado"] is False
        assert resultado["mensaje"] == MSG_NO_START_AUN
    finally:
        ts_module.settings.telegram_bot_token = original_token
        ts_module.settings.telegram_bot_username = original_username


@pytest.mark.asyncio
async def test_enviar_prueba_no_vinculado_levanta_conflict():
    """Si no está vinculado, levanta ConflictError (-> 400 en routes)."""
    session, usuario_repo, usuario = _armar_service_con_usuario(chat_id_telegram=None)
    svc = TelegramService(session=session, usuario_repo=usuario_repo)
    with pytest.raises(ConflictError, match=MSG_NO_VINCULADO):
        await svc.enviar_prueba(id_usuario=1)


@pytest.mark.asyncio
async def test_enviar_prueba_bot_no_configurado_levanta_external():
    """Si el bot no está configurado, levanta ExternalAPIError (-> 503 en routes)."""
    import app.services.telegram_service as ts_module

    original_token = ts_module.settings.telegram_bot_token
    original_username = ts_module.settings.telegram_bot_username
    ts_module.settings.telegram_bot_token = ""
    ts_module.settings.telegram_bot_username = ""
    try:
        session, usuario_repo, usuario = _armar_service_con_usuario(chat_id_telegram="123456789")
        svc = TelegramService(session=session, usuario_repo=usuario_repo)
        with pytest.raises(ExternalAPIError):
            await svc.enviar_prueba(id_usuario=1)
    finally:
        ts_module.settings.telegram_bot_token = original_token
        ts_module.settings.telegram_bot_username = original_username


@pytest.mark.asyncio
async def test_enviar_prueba_exitoso():
    """Envía mensaje de prueba y retorna enviado=True."""
    import app.services.telegram_service as ts_module

    original_token = ts_module.settings.telegram_bot_token
    original_username = ts_module.settings.telegram_bot_username
    ts_module.settings.telegram_bot_token = "123:TOKEN"
    ts_module.settings.telegram_bot_username = "CaciqueFutBot"
    try:
        session, usuario_repo, usuario = _armar_service_con_usuario(chat_id_telegram="123456789")

        client_mock = MagicMock()
        client_mock.__aenter__.return_value = client_mock
        client_mock.send_message = AsyncMock()

        with patch.object(ts_module, "TelegramClient", return_value=client_mock):
            svc = TelegramService(session=session, usuario_repo=usuario_repo)
            resultado = await svc.enviar_prueba(id_usuario=1)

        assert resultado["enviado"] is True
        assert resultado["chat_id_telegram"] == "123456789"
        client_mock.send_message.assert_awaited_once_with(
            "123456789", "Alerta de prueba de Cacique: tus notificaciones están funcionando."
        )
    finally:
        ts_module.settings.telegram_bot_token = original_token
        ts_module.settings.telegram_bot_username = original_username


@pytest.mark.asyncio
async def test_desvincular_limpia_chat_id():
    """La desvinculación pone chat_id_telegram = None en usuario y suscripciones."""
    import app.services.telegram_service as ts_module

    session, usuario_repo, usuario = _armar_service_con_usuario(chat_id_telegram="123456789")
    usuario_repo.get = AsyncMock(return_value=usuario)

    favorites_mock = MagicMock()
    favorites_mock.desvincular_telegram_usuario = AsyncMock()

    with patch.object(ts_module, "FavoritesService", return_value=favorites_mock):
        svc = TelegramService(session=session, usuario_repo=usuario_repo)
        resultado = await svc.desvincular(id_usuario=1)

    assert resultado["vinculado"] is False
    assert resultado["chat_id_telegram"] is None
    favorites_mock.desvincular_telegram_usuario.assert_awaited_once_with(1)


# ---------------------------------------------------------------------------
# Cliente: get_updates y send_message mapeados a DTOs (sin red)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cliente_get_updates_mapea_dto():
    """El cliente mapea la respuesta cruda de getUpdates a TelegramUpdateDTO."""
    with patch.object(TelegramClient, "client", new_callable=MagicMock) as mock_client:
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "ok": True,
            "result": [
                {
                    "update_id": 1,
                    "message": {"text": "/start tok123", "chat": {"id": 555}},
                }
            ],
        }
        mock_client.post = AsyncMock(return_value=mock_response)

        async with TelegramClient(bot_token="123:TOKEN") as client:
            updates = await client.get_updates()

        assert len(updates) == 1
        assert updates[0].update_id == 1
        assert updates[0].message_text == "/start tok123"
        assert updates[0].chat_id == "555"


@pytest.mark.asyncio
async def test_cliente_send_message_retorna_dto():
    """send_message retorna TelegramSendResultDTO con ok=True."""
    with patch.object(TelegramClient, "client", new_callable=MagicMock) as mock_client:
        mock_response = MagicMock()
        mock_response.json.return_value = {"ok": True, "result": {"message_id": 42}}
        mock_client.post = AsyncMock(return_value=mock_response)

        async with TelegramClient(bot_token="123:TOKEN") as client:
            resultado = await client.send_message("555", "hola")

        assert isinstance(resultado, TelegramError) is False
        assert resultado.ok is True
        assert resultado.message_id == 42


# ---------------------------------------------------------------------------
# TelegramError no es un TelegramSendResultDTO (sanidad de tipos)
# ---------------------------------------------------------------------------


def test_telegram_error_es_domain_error():
    """TelegramError es una excepción de dominio, no se propaga a capas superiores."""
    err = TelegramError("falla", status_code=502)
    assert err.message == "falla"
    assert err.status_code == 502
    assert isinstance(err, Exception)
