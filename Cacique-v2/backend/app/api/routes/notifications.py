from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.database import get_async_session
from app.models.user import Usuario
from app.schemas.notifications import NotificationsResponse
from app.services.notifications_service import LIMIT_DEFAULT, LIMIT_MAX, NotificationsService

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=NotificationsResponse)
async def list_notifications(
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
    limit: Annotated[
        int,
        Query(ge=1, le=LIMIT_MAX, description="Máximo de notificaciones a devolver"),
    ] = LIMIT_DEFAULT,
) -> NotificationsResponse:
    """Notificaciones agregadas de los equipos favoritos del usuario autenticado.

    100% read-only: combina partidos (en vivo / próximos / finalizados recientes)
    con noticias cacheadas de ESPN filtradas por los equipos favoritos.
    """
    service = NotificationsService(session)
    return await service.get_notifications(current_user.id_usuario, limit=limit)
