from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.core.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    get_password_hash,
    verify_password,
)
from app.models.content import Reporte
from app.models.user import Usuario
from app.repositories.user import UsuarioEquipoSubRepository, UsuarioRepository
from app.schemas.auth import Token, UserCreate, UserLogin, UserResponse

MSG_EMAIL_DUPLICADO = "El correo electrónico ya está registrado"
MSG_USUARIO_DUPLICADO = "El nombre de usuario ya está en uso"
MSG_CREDENCIALES_INVALIDAS = "Email o contraseña incorrectos"
MSG_PASSWORD_ACTUAL_INCORRECTA = "La contraseña actual es incorrecta"
MSG_USUARIO_NO_ENCONTRADO = "Usuario no encontrado"


class AuthService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.usuario_repo = UsuarioRepository(session)

    async def register(self, user_data: UserCreate) -> Token:
        """Register a new user and return access token."""
        # Normalizar email: trim + lowercase
        correo = user_data.correo.strip().lower()

        # Check if email already exists
        existing_email = await self.usuario_repo.get_by_email(correo)
        if existing_email:
            raise ValueError(MSG_EMAIL_DUPLICADO)

        # Check if username already exists
        existing_username = await self.usuario_repo.get_by_username(user_data.nombre_usuario)
        if existing_username:
            raise ValueError(MSG_USUARIO_DUPLICADO)

        # Hash password
        hashed_password = get_password_hash(user_data.contrasena)

        # Create user
        usuario = Usuario(
            correo=correo,
            contrasena_hash=hashed_password,
            nombre_usuario=user_data.nombre_usuario,
            es_admin=False,
        )
        self.session.add(usuario)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(usuario)

        # Create access token
        access_token = create_access_token(
            data={"sub": str(usuario.id_usuario)},
            expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        )

        return Token(
            access_token=access_token,
            token_type="bearer",
            user=UserResponse.from_orm(usuario),
        )

    async def login(self, credentials: UserLogin) -> Token:
        """Authenticate user and return access token."""
        # Normalizar email: trim + lowercase
        identificador = credentials.username_or_email.strip()
        if "@" in identificador:
            identificador = identificador.lower()
            usuario = await self.usuario_repo.get_by_email(identificador)
        else:
            usuario = await self.usuario_repo.get_by_username(identificador)

        if not usuario:
            raise ValueError(MSG_CREDENCIALES_INVALIDAS)

        if not verify_password(credentials.contrasena, usuario.contrasena_hash):
            raise ValueError(MSG_CREDENCIALES_INVALIDAS)

        if not usuario.activo:
            raise ValueError("Cuenta desactivada. Contactá al administrador.")

        # Create access token
        access_token = create_access_token(
            data={"sub": str(usuario.id_usuario)},
            expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        )

        return Token(
            access_token=access_token,
            token_type="bearer",
            user=UserResponse.from_orm(usuario),
        )

    async def get_current_user(self, user_id: int) -> Usuario | None:
        """Get user by ID."""
        return await self.usuario_repo.get(user_id)

    async def update_profile(
        self, user_id: int, nombre_usuario: str | None = None, correo: str | None = None
    ) -> Usuario | None:
        """Update user profile (username and/or email)."""
        usuario = await self.usuario_repo.get(user_id)
        if not usuario:
            return None

        if nombre_usuario is not None and nombre_usuario != usuario.nombre_usuario:
            existing = await self.usuario_repo.get_by_username(nombre_usuario)
            if existing and existing.id_usuario != user_id:
                raise ConflictError(MSG_USUARIO_DUPLICADO)
            usuario.nombre_usuario = nombre_usuario

        if correo is not None:
            correo = correo.strip().lower()
            if correo != usuario.correo:
                existing = await self.usuario_repo.get_by_email(correo)
                if existing and existing.id_usuario != user_id:
                    raise ConflictError(MSG_EMAIL_DUPLICADO)
                usuario.correo = correo

        await self.session.commit()
        await self.session.refresh(usuario)
        return usuario

    async def change_password(self, user_id: int, current_password: str, new_password: str) -> None:
        """Change the user's password after verifying the current one."""
        usuario = await self.usuario_repo.get(user_id)
        if not usuario:
            raise ConflictError(MSG_USUARIO_NO_ENCONTRADO)

        if not verify_password(current_password, usuario.contrasena_hash):
            raise ValueError(MSG_PASSWORD_ACTUAL_INCORRECTA)

        usuario.contrasena_hash = get_password_hash(new_password)
        await self.session.commit()

    async def delete_account(self, user_id: int) -> None:
        """Delete the user account and all dependent rows in one transaction."""
        usuario = await self.usuario_repo.get(user_id)
        if not usuario:
            return

        # Borrar suscripciones dependientes explícitamente (mismo tx que el usuario)
        sub_repo = UsuarioEquipoSubRepository(self.session)
        subs = await sub_repo.get_by_usuario(user_id)
        for sub in subs:
            await self.session.delete(sub)

        # Borrar reportes del usuario (FK con ondelete CASCADE, pero ser explícitos)
        from sqlalchemy import delete

        await self.session.execute(delete(Reporte).where(Reporte.id_usuario == user_id))

        await self.session.delete(usuario)
        await self.session.commit()
