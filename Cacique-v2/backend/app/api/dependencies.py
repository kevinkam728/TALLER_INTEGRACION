from typing import Annotated, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.security import decode_access_token, get_token_user_id
from app.schemas.auth import TokenData
from app.models.user import Usuario
from app.repositories.user import UsuarioRepository

# Esquema OAuth2 centralizado
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


async def get_current_user_token(
    token: Annotated[Optional[str], Depends(oauth2_scheme)],
) -> TokenData:
    """Dependency to get current user from JWT token."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return TokenData(user_id=int(user_id))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    token_data: Annotated[TokenData, Depends(get_current_user_token)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
) -> Usuario:
    """Dependency to get current authenticated user."""
    if token_data.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )

    usuario_repo = UsuarioRepository(session)
    usuario = await usuario_repo.get(token_data.user_id)
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    return usuario


async def get_current_optional_user(
    token: Annotated[Optional[str], Depends(oauth2_scheme)],
) -> TokenData | None:
    """Optional authentication - returns None if not authenticated."""
    if not token:
        return None
    payload = decode_access_token(token)
    if payload is None:
        return None
    user_id = payload.get("sub")
    if user_id is None:
        return None
    try:
        return TokenData(user_id=int(user_id))
    except (ValueError, TypeError):
        return None


async def get_current_admin_user(
    current_user: Annotated[Usuario, Depends(get_current_user)],
) -> Usuario:
    """Dependency to ensure current user is admin."""
    if not current_user.es_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return current_user


async def get_current_active_user(
    current_user: Annotated[Usuario, Depends(get_current_user)],
) -> Usuario:
    """Dependency para usuario autenticado y ACTIVO.

    401 si no esta autenticado (lo resuelve get_current_user).
    403 si la cuenta esta inactiva.
    """
    if not current_user.activo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cuenta inactiva",
        )
    return current_user


# Alias explicito para el panel de administrador.
require_admin = get_current_admin_user