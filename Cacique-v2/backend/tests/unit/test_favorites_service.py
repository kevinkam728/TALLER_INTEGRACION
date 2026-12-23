"""Tests unitarios para FavoritesService (sin DB ni red)."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.exceptions import NotFoundError
from app.services.favorites_service import FavoritesService


@pytest.fixture
def service(mock_session):
    with (
        patch("app.services.favorites_service.UsuarioRepository") as mock_usuario_repo,
        patch("app.services.favorites_service.EquipoRepository") as mock_equipo_repo,
        patch("app.services.favorites_service.UsuarioEquipoSubRepository") as mock_sub_repo,
    ):
        mock_usuario_repo.return_value.get = AsyncMock(return_value=None)
        mock_equipo_repo.return_value.get = AsyncMock(return_value=None)
        mock_sub_repo.return_value.upsert = AsyncMock(return_value=MagicMock())
        svc = FavoritesService(mock_session)
        svc.usuario_repo = mock_usuario_repo.return_value
        svc.equipo_repo = mock_equipo_repo.return_value
        svc.sub_repo = mock_sub_repo.return_value
        yield svc


@pytest.mark.asyncio
async def test_add_favorite_usuario_no_existe(service):
    """Debe levantar NotFoundError si el usuario no existe."""
    service.usuario_repo.get = AsyncMock(return_value=None)
    with pytest.raises(NotFoundError):
        await service.add_favorite(id_usuario=1, id_equipo=10)


@pytest.mark.asyncio
async def test_add_favorite_equipo_no_existe(service):
    """Debe levantar NotFoundError si el equipo no existe."""
    service.usuario_repo.get = AsyncMock(return_value=MagicMock(id_usuario=1))
    service.equipo_repo.get = AsyncMock(return_value=None)
    with pytest.raises(NotFoundError):
        await service.add_favorite(id_usuario=1, id_equipo=10)


@pytest.mark.asyncio
async def test_add_favorite_exitoso(service):
    """Debe hacer upsert idempotente y retornar la suscripción."""
    usuario = MagicMock(id_usuario=1, chat_id_telegram=None)
    equipo = MagicMock(id_equipo=10)
    sub = MagicMock(id_usuario=1, id_equipo=10)
    service.usuario_repo.get = AsyncMock(return_value=usuario)
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.sub_repo.upsert = AsyncMock(return_value=sub)
    service.session.commit = AsyncMock()

    resultado = await service.add_favorite(id_usuario=1, id_equipo=10)

    assert resultado is sub
    service.sub_repo.upsert.assert_awaited_once_with(
        id_usuario=1,
        id_equipo=10,
        tipo_alerta="todos",
        chat_id_telegram=None,
    )
    service.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_remove_favorite_no_existe(service):
    """Debe levantar NotFoundError si la suscripción no existe."""
    service.equipo_repo.get = AsyncMock(return_value=MagicMock(id_equipo=10))
    mock_result = MagicMock(scalar_one_or_none=MagicMock(return_value=None))
    service.session.execute = AsyncMock(return_value=mock_result)
    with pytest.raises(NotFoundError):
        await service.remove_favorite(id_usuario=1, id_equipo=10)


@pytest.mark.asyncio
async def test_remove_favorite_exitoso(service):
    """Debe eliminar la suscripción y hacer commit."""
    equipo = MagicMock(id_equipo=10)
    sub = MagicMock()
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    mock_result = MagicMock(scalar_one_or_none=MagicMock(return_value=sub))
    service.session.execute = AsyncMock(return_value=mock_result)
    service.session.delete = AsyncMock()
    service.session.flush = AsyncMock()
    service.session.commit = AsyncMock()

    await service.remove_favorite(id_usuario=1, id_equipo=10)

    service.session.delete.assert_awaited_once_with(sub)
    service.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_favorites_usuario_no_existe(service):
    """Debe levantar NotFoundError si el usuario no existe."""
    service.usuario_repo.get = AsyncMock(return_value=None)
    with pytest.raises(NotFoundError):
        await service.list_favorites(id_usuario=1)


@pytest.mark.asyncio
async def test_list_favorites_exitoso(service):
    """Debe retornar las suscripciones del usuario."""
    usuario = MagicMock(id_usuario=1)
    subs = [MagicMock(id_equipo=10), MagicMock(id_equipo=20)]
    service.usuario_repo.get = AsyncMock(return_value=usuario)
    service.sub_repo.get_by_usuario = AsyncMock(return_value=subs)

    resultado = await service.list_favorites(id_usuario=1)

    assert resultado == subs
    service.sub_repo.get_by_usuario.assert_awaited_once_with(1)


@pytest.mark.asyncio
async def test_set_tipo_alerta_valor_permitido(service):
    """Debe actualizar tipo_alerta y hacer commit cuando el valor es permitido."""
    usuario = MagicMock(id_usuario=1)
    equipo = MagicMock(id_equipo=10)
    sub = MagicMock(id_usuario=1, id_equipo=10, tipo_alerta="todos")
    service.usuario_repo.get = AsyncMock(return_value=usuario)
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.sub_repo.get_sub_by_usuario_equipo = AsyncMock(return_value=sub)
    service.session.commit = AsyncMock()

    await service.set_tipo_alerta(id_usuario=1, id_equipo=10, tipo_alerta="gol")

    assert sub.tipo_alerta == "gol"
    service.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_tipo_alerta_inicio_fin_permitido(service):
    """'inicio_fin' es un valor permitido moderno."""
    usuario = MagicMock(id_usuario=1)
    equipo = MagicMock(id_equipo=10)
    sub = MagicMock(id_usuario=1, id_equipo=10, tipo_alerta="todos")
    service.usuario_repo.get = AsyncMock(return_value=usuario)
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.sub_repo.get_sub_by_usuario_equipo = AsyncMock(return_value=sub)
    service.session.commit = AsyncMock()

    await service.set_tipo_alerta(id_usuario=1, id_equipo=10, tipo_alerta="inicio_fin")

    assert sub.tipo_alerta == "inicio_fin"
    service.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_tipo_alerta_probabilidad_permitido(service):
    """'probabilidad' es un valor permitido moderno."""
    usuario = MagicMock(id_usuario=1)
    equipo = MagicMock(id_equipo=10)
    sub = MagicMock(id_usuario=1, id_equipo=10, tipo_alerta="todos")
    service.usuario_repo.get = AsyncMock(return_value=usuario)
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.sub_repo.get_sub_by_usuario_equipo = AsyncMock(return_value=sub)
    service.session.commit = AsyncMock()

    await service.set_tipo_alerta(id_usuario=1, id_equipo=10, tipo_alerta="probabilidad")

    assert sub.tipo_alerta == "probabilidad"
    service.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_tipo_alerta_valor_no_permitido(service):
    """Debe levantar ValueError si el tipo_alerta no está permitido."""
    service.equipo_repo.get = AsyncMock(return_value=MagicMock(id_equipo=10))
    with pytest.raises(ValueError, match="tipo_alerta no permitido"):
        await service.set_tipo_alerta(id_usuario=1, id_equipo=10, tipo_alerta="inesperado")


@pytest.mark.asyncio
async def test_set_tipo_alerta_inicio_compatibilidad(service):
    """'inicio' (legacy) se acepta por compatibilidad hacia atrás."""
    usuario = MagicMock(id_usuario=1)
    equipo = MagicMock(id_equipo=10)
    sub = MagicMock(id_usuario=1, id_equipo=10, tipo_alerta="todos")
    service.usuario_repo.get = AsyncMock(return_value=usuario)
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.sub_repo.get_sub_by_usuario_equipo = AsyncMock(return_value=sub)
    service.session.commit = AsyncMock()

    await service.set_tipo_alerta(id_usuario=1, id_equipo=10, tipo_alerta="inicio")

    assert sub.tipo_alerta == "inicio"
    service.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_tipo_alerta_final_compatibilidad(service):
    """'final' (legacy) se acepta por compatibilidad hacia atrás."""
    usuario = MagicMock(id_usuario=1)
    equipo = MagicMock(id_equipo=10)
    sub = MagicMock(id_usuario=1, id_equipo=10, tipo_alerta="todos")
    service.usuario_repo.get = AsyncMock(return_value=usuario)
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.sub_repo.get_sub_by_usuario_equipo = AsyncMock(return_value=sub)
    service.session.commit = AsyncMock()

    await service.set_tipo_alerta(id_usuario=1, id_equipo=10, tipo_alerta="final")

    assert sub.tipo_alerta == "final"
    service.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_tipo_alerta_none_guarda_vacio(service):
    """'none' debe guardar tipo_alerta vacío."""
    usuario = MagicMock(id_usuario=1)
    equipo = MagicMock(id_equipo=10)
    sub = MagicMock(id_usuario=1, id_equipo=10, tipo_alerta="todos")
    service.usuario_repo.get = AsyncMock(return_value=usuario)
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.sub_repo.get_sub_by_usuario_equipo = AsyncMock(return_value=sub)
    service.session.commit = AsyncMock()

    await service.set_tipo_alerta(id_usuario=1, id_equipo=10, tipo_alerta="none")

    assert sub.tipo_alerta == ""


@pytest.mark.asyncio
async def test_set_chat_id_telegram_guarda(service):
    """Debe guardar el chat_id_telegram en la suscripción."""
    equipo = MagicMock(id_equipo=10)
    sub = MagicMock(id_usuario=1, id_equipo=10, chat_id_telegram=None)
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.sub_repo.get_sub_by_usuario_equipo = AsyncMock(return_value=sub)
    service.session.commit = AsyncMock()

    await service.set_chat_id_telegram(id_usuario=1, id_equipo=10, chat_id_telegram="123456789")

    assert sub.chat_id_telegram == "123456789"
    service.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_desvincular_telegram_pone_none(service):
    """Debe desvincular (chat_id_telegram = None)."""
    equipo = MagicMock(id_equipo=10)
    sub = MagicMock(id_usuario=1, id_equipo=10, chat_id_telegram="123456789")
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.sub_repo.get_sub_by_usuario_equipo = AsyncMock(return_value=sub)
    service.session.commit = AsyncMock()

    await service.desvincular_telegram(id_usuario=1, id_equipo=10)

    assert sub.chat_id_telegram is None
    service.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_telegram_status_sin_bot(service):
    """get_telegram_status reporta bot_configurado False sin TELEGRAM_BOT_TOKEN."""
    import app.services.favorites_service as fs

    original = fs.settings.telegram_bot_token
    fs.settings.telegram_bot_token = None
    try:
        sub_sin = MagicMock(id_usuario=1, id_equipo=10, chat_id_telegram=None)
        service.sub_repo.get_by_usuario = AsyncMock(return_value=[sub_sin])
        service.usuario_repo.get = AsyncMock(return_value=MagicMock(chat_id_telegram=None))
        status = await service.get_telegram_status(id_usuario=1)
        assert status["bot_configurado"] is False
        assert status["vinculado"] is False
        assert status["chat_id_telegram"] is None
    finally:
        fs.settings.telegram_bot_token = original
