from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.database import get_async_session
from app.core.exceptions import ConflictError, ExternalAPIError, NotFoundError
from app.models.user import Usuario
from app.repositories.team import EquipoRepository
from app.schemas.favorites import (
    FavoritesResponse,
    FavoriteTeamAdd,
    FavoriteTeamResponse,
)
from app.schemas.team import (
    TelegramLinkResponse,
    TelegramLinkUpdate,
    TelegramStatusDTO,
    TelegramTestResponse,
    TelegramUnlinkResponse,
    TelegramVerifyResponse,
    TipoAlertaUpdate,
)
from app.services.favorites_service import FavoritesService
from app.services.telegram_service import TelegramService

router = APIRouter(prefix="/api/favorites", tags=["favorites"])


@router.get("", response_model=FavoritesResponse)
async def list_favorites(
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> FavoritesResponse:
    """Lista equipos favoritos del usuario autenticado."""
    from app.repositories.team import EquipoRepository

    service = FavoritesService(session)
    subs = await service.list_favorites(current_user.id_usuario)

    equipo_repo = EquipoRepository(session)
    favoritos: list[FavoriteTeamResponse] = []
    for sub in subs:
        equipo = await equipo_repo.get(sub.id_equipo)
        if equipo:
            favoritos.append(
                FavoriteTeamResponse(
                    id_equipo=equipo.id_equipo,
                    nombre=equipo.nombre,
                    escudo_url=equipo.escudo_url,
                    pais=equipo.pais,
                    estadio=equipo.estadio,
                    tipo_alerta=sub.tipo_alerta,
                    chat_id_telegram=sub.chat_id_telegram,
                )
            )

    return FavoritesResponse(equipos=favoritos, total=len(favoritos))


@router.post(
    "/teams/{team_id}",
    response_model=FavoriteTeamResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_favorite_team(
    team_id: int,
    request: FavoriteTeamAdd,
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> FavoriteTeamResponse:
    """Añade un equipo a favoritos del usuario."""
    service = FavoritesService(session)
    try:
        sub = await service.add_favorite(
            id_usuario=current_user.id_usuario,
            id_equipo=team_id,
            tipo_alerta=request.tipo_alerta,
            chat_id_telegram=request.chat_id_telegram,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    from app.repositories.team import EquipoRepository

    equipo_repo = EquipoRepository(session)
    equipo = await equipo_repo.get(team_id)
    if equipo is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")

    return FavoriteTeamResponse(
        id_equipo=equipo.id_equipo,
        nombre=equipo.nombre,
        escudo_url=equipo.escudo_url,
        pais=equipo.pais,
        estadio=equipo.estadio,
        tipo_alerta=sub.tipo_alerta,
        chat_id_telegram=sub.chat_id_telegram,
    )


@router.delete("/teams/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_favorite_team(
    team_id: int,
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> None:
    """Elimina un equipo de favoritos del usuario."""
    service = FavoritesService(session)
    try:
        await service.remove_favorite(
            id_usuario=current_user.id_usuario,
            id_equipo=team_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch(
    "/teams/{team_id}/alert",
    response_model=FavoriteTeamResponse,
)
async def update_tipo_alerta(
    team_id: int,
    request: TipoAlertaUpdate,
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> FavoriteTeamResponse:
    """Actualiza el tipo_alerta de un equipo favorito del usuario."""
    service = FavoritesService(session)
    try:
        sub = await service.set_tipo_alerta(
            id_usuario=current_user.id_usuario,
            id_equipo=team_id,
            tipo_alerta=request.tipo_alerta,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    equipo_repo = EquipoRepository(session)
    equipo = await equipo_repo.get(team_id)
    if equipo is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")

    return FavoriteTeamResponse(
        id_equipo=equipo.id_equipo,
        nombre=equipo.nombre,
        escudo_url=equipo.escudo_url,
        pais=equipo.pais,
        estadio=equipo.estadio,
        tipo_alerta=sub.tipo_alerta,
        chat_id_telegram=sub.chat_id_telegram,
    )


@router.patch(
    "/teams/{team_id}/telegram",
    response_model=FavoriteTeamResponse,
)
async def update_chat_id_telegram(
    team_id: int,
    request: TelegramLinkUpdate,
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> FavoriteTeamResponse:
    """Guarda o desvincula el chat_id_telegram de una suscripción favorita."""
    service = FavoritesService(session)
    try:
        sub = await service.set_chat_id_telegram(
            id_usuario=current_user.id_usuario,
            id_equipo=team_id,
            chat_id_telegram=request.chat_id_telegram,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    equipo_repo = EquipoRepository(session)
    equipo = await equipo_repo.get(team_id)
    if equipo is None:
        raise HTTPException(status_code=404, detail="Equipo no encontrado")

    return FavoriteTeamResponse(
        id_equipo=equipo.id_equipo,
        nombre=equipo.nombre,
        escudo_url=equipo.escudo_url,
        pais=equipo.pais,
        estadio=equipo.estadio,
        tipo_alerta=sub.tipo_alerta,
        chat_id_telegram=sub.chat_id_telegram,
    )


@router.get(
    "/telegram/status",
    response_model=TelegramStatusDTO,
)
async def get_telegram_status(
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> TelegramStatusDTO:
    """Estado real de Telegram para el usuario autenticado (sin enviar mensajes)."""
    service = FavoritesService(session)
    status = await service.get_telegram_status(current_user.id_usuario)
    return TelegramStatusDTO.model_validate(status)


def _mapear_error_telegram(exc: Exception) -> HTTPException:
    """Mapea excepciones de dominio de Telegram a HTTPException (solo en routes)."""
    if isinstance(exc, ExternalAPIError):
        code = exc.status_code or status.HTTP_503_SERVICE_UNAVAILABLE
        return HTTPException(status_code=code, detail=str(exc))
    if isinstance(exc, ConflictError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if isinstance(exc, NotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post(
    "/telegram/link",
    response_model=TelegramLinkResponse,
)
async def crear_enlace_telegram(
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> TelegramLinkResponse:
    """Genera el deep link de vinculación de Telegram para el usuario."""
    service = TelegramService(session)
    try:
        data = await service.generar_deep_link(current_user.id_usuario)
    except ExternalAPIError as exc:
        raise _mapear_error_telegram(exc) from exc
    return TelegramLinkResponse.model_validate(data)


@router.post(
    "/telegram/verify",
    response_model=TelegramVerifyResponse,
)
async def verificar_telegram(
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> TelegramVerifyResponse:
    """Verifica si el usuario envió /start <token> al bot y lo vincula."""
    service = TelegramService(session)
    try:
        data = await service.verificar_vinculacion(current_user.id_usuario)
    except ExternalAPIError as exc:
        raise _mapear_error_telegram(exc) from exc
    return TelegramVerifyResponse.model_validate(data)


@router.post(
    "/telegram/test",
    response_model=TelegramTestResponse,
)
async def enviar_telegram_test(
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> TelegramTestResponse:
    """Envía una notificación de prueba si el usuario está vinculado."""
    service = TelegramService(session)
    try:
        data = await service.enviar_prueba(current_user.id_usuario)
    except (ExternalAPIError, ConflictError, NotFoundError) as exc:
        raise _mapear_error_telegram(exc) from exc
    return TelegramTestResponse.model_validate(data)


@router.delete(
    "/telegram/link",
    response_model=TelegramUnlinkResponse,
)
async def desvincular_telegram(
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> TelegramUnlinkResponse:
    """Desvincula la cuenta de Telegram del usuario."""
    service = TelegramService(session)
    try:
        data = await service.desvincular(current_user.id_usuario)
    except NotFoundError as exc:
        raise _mapear_error_telegram(exc) from exc
    return TelegramUnlinkResponse.model_validate(data)
