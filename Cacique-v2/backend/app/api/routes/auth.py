from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.database import get_async_session
from app.core.exceptions import ConflictError
from app.models.user import Usuario
from app.schemas.auth import (
    ChangePasswordDTO,
    Message,
    Token,
    UserCreate,
    UserLogin,
    UserResponse,
    UserUpdateDTO,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
async def register(
    user_data: UserCreate,
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Register a new user."""
    auth_service = AuthService(session)
    try:
        return await auth_service.register(user_data)
    except ValueError as e:
        if "ya está registrado" in str(e):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(e),
            ) from None
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from None


@router.post("/login", response_model=Token)
async def login(
    credentials: UserLogin,
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Login with email/username and password."""
    auth_service = AuthService(session)
    try:
        return await auth_service.login(credentials)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        ) from None


@router.post("/logout", response_model=Message, status_code=status.HTTP_200_OK)
async def logout():
    """Logout endpoint. With Bearer tokens the client clears the stored token."""
    return Message(mensaje="Sesión cerrada correctamente")


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: Annotated[Usuario, Depends(get_current_user)],
):
    """Get current user profile (read-only)."""
    return UserResponse.model_validate(current_user)


@router.patch("/me", response_model=UserResponse)
async def update_me(
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
    data: UserUpdateDTO,
):
    """Update current user profile (username and/or email)."""
    auth_service = AuthService(session)
    try:
        updated_user = await auth_service.update_profile(
            current_user.id_usuario,
            nombre_usuario=data.nombre_usuario,
            correo=data.correo,
        )
        if not updated_user:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")
        return UserResponse.model_validate(updated_user)
    except ConflictError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        ) from None


@router.post("/change-password", response_model=Message, status_code=status.HTTP_200_OK)
async def change_password(
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
    data: ChangePasswordDTO,
):
    """Change the authenticated user's password."""
    auth_service = AuthService(session)
    try:
        await auth_service.change_password(
            current_user.id_usuario,
            data.current_password,
            data.new_password,
        )
        return Message(mensaje="Contraseña actualizada correctamente")
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from None


@router.delete("/me", response_model=Message, status_code=status.HTTP_200_OK)
async def delete_me(
    current_user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Delete the authenticated user account and all dependent data."""
    auth_service = AuthService(session)
    await auth_service.delete_account(current_user.id_usuario)
    return Message(mensaje="Cuenta eliminada correctamente")
