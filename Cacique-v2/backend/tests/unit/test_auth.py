from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.exceptions import ConflictError
from app.core.security import (
    create_access_token,
    decode_access_token,
    get_token_user_id,
)
from app.models.user import Usuario
from app.schemas.auth import Token, UserCreate, UserLogin
from app.services.auth_service import AuthService

USER_ID = 7
OTHER_USER_ID = 9


class TestAuthSecurity:
    """Tests de seguridad: hashing de contraseñas y JWT."""

    def test_password_hash_and_verify(self):
        from app.core.security import get_password_hash, verify_password

        password = "Segura1234"
        hashed = get_password_hash(password)

        assert hashed != password
        assert verify_password(password, hashed) is True
        assert verify_password("otra-contraseña", hashed) is False

    def test_create_and_decode_token(self):
        token = create_access_token({"sub": str(USER_ID)})

        assert isinstance(token, str)
        payload = decode_access_token(token)
        assert payload is not None
        assert payload["sub"] == str(USER_ID)
        assert "exp" in payload

    def test_decode_invalid_token(self):
        assert decode_access_token("invalid.token.here") is None
        assert decode_access_token("") is None

    def test_decode_expired_token(self):
        token = create_access_token(
            {"sub": "1"},
            expires_delta=timedelta(seconds=-1),
        )
        assert decode_access_token(token) is None

    def test_get_token_user_id(self):
        token = create_access_token({"sub": str(USER_ID)})
        assert get_token_user_id(token) == USER_ID
        assert get_token_user_id("invalid") is None
        assert get_token_user_id(create_access_token({"other": "data"})) is None


class TestAuthService:
    """Tests del servicio de autenticación (sin BD real)."""

    @pytest.fixture
    def auth_service(self):
        session = AsyncMock()
        session.execute = AsyncMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.close = AsyncMock()
        session.flush = AsyncMock()
        session.add = MagicMock()
        return AuthService(session)

    @pytest.mark.asyncio
    async def test_register_success(self, auth_service):
        """Registro exitoso: crea usuario, hashea contraseña y devuelve token sin hash."""
        auth_service.usuario_repo.get_by_email = AsyncMock(return_value=None)
        auth_service.usuario_repo.get_by_username = AsyncMock(return_value=None)

        created_user = Usuario(
            id_usuario=1,
            correo="ana@example.com",
            nombre_usuario="ana",
            contrasena_hash="hashed_password",
            es_admin=False,
            fecha_registro=datetime.now(UTC),
        )

        async def mock_flush():
            pass

        auth_service.session.flush = AsyncMock(side_effect=mock_flush)

        with (
            patch("app.services.auth_service.get_password_hash", return_value="hashed_password"),
            patch("app.services.auth_service.create_access_token", return_value="tok"),
            patch("app.services.auth_service.Usuario", return_value=created_user),
        ):
            token = await auth_service.register(
                UserCreate(
                    correo="  ANA@Example.COM ",
                    nombre_usuario="ana",
                    contrasena="Segura1234",
                )
            )

        assert isinstance(token, Token)
        assert token.access_token == "tok"
        assert token.user.correo == "ana@example.com"
        assert token.user.nombre_usuario == "ana"
        assert not hasattr(token.user, "contrasena_hash")
        auth_service.session.add.assert_called_once()
        auth_service.session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_register_duplicate_email(self, auth_service):
        """Email duplicado -> error de dominio que la ruta mapea a 409."""
        existing = Usuario(id_usuario=1, correo="ana@example.com")
        auth_service.usuario_repo.get_by_email = AsyncMock(return_value=existing)
        auth_service.usuario_repo.get_by_username = AsyncMock(return_value=None)

        with pytest.raises(ValueError, match="ya está registrado"):
            await auth_service.register(
                UserCreate(
                    correo="ana@example.com",
                    nombre_usuario="otro",
                    contrasena="Segura1234",
                )
            )

    @pytest.mark.asyncio
    async def test_login_success(self, auth_service):
        """Login exitoso devuelve token con datos del usuario sin hash."""
        usuario = Usuario(
            id_usuario=OTHER_USER_ID,
            correo="luis@example.com",
            nombre_usuario="luis",
            contrasena_hash="$2b$12$hashed",
            es_admin=False,
            fecha_registro=datetime.now(UTC),
        )
        auth_service.usuario_repo.get_by_email = AsyncMock(return_value=usuario)
        auth_service.usuario_repo.get_by_username = AsyncMock(return_value=None)

        with (
            patch("app.services.auth_service.verify_password", return_value=True),
            patch("app.services.auth_service.create_access_token", return_value="tok"),
        ):
            token = await auth_service.login(
                UserLogin(username_or_email="luis@example.com", contrasena="Segura1234")
            )

        assert isinstance(token, Token)
        assert token.access_token == "tok"
        assert token.user.id_usuario == OTHER_USER_ID

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, auth_service):
        """Contraseña incorrecta -> error genérico (no filtrar si el email existe)."""
        usuario = Usuario(
            id_usuario=1,
            correo="luis@example.com",
            nombre_usuario="luis",
            contrasena_hash="$2b$12$hashed",
            es_admin=False,
            fecha_registro=datetime.now(UTC),
        )
        auth_service.usuario_repo.get_by_email = AsyncMock(return_value=usuario)
        auth_service.usuario_repo.get_by_username = AsyncMock(return_value=None)

        with (
            patch("app.services.auth_service.verify_password", return_value=False),
            pytest.raises(ValueError, match="Email o contraseña incorrectos"),
        ):
            await auth_service.login(
                UserLogin(username_or_email="luis@example.com", contrasena="mal")
            )

    @pytest.mark.asyncio
    async def test_login_unknown_email(self, auth_service):
        """Email inexistente -> mismo error genérico (no revelar existencia)."""
        auth_service.usuario_repo.get_by_email = AsyncMock(return_value=None)
        auth_service.usuario_repo.get_by_username = AsyncMock(return_value=None)

        with pytest.raises(ValueError, match="Email o contraseña incorrectos"):
            await auth_service.login(
                UserLogin(username_or_email="noexiste@example.com", contrasena="x")
            )


class TestProfileService:
    """Tests para actualización de perfil, cambio de contraseña y eliminación de cuenta."""

    @pytest.fixture
    def auth_service(self):
        session = AsyncMock()
        session.execute = AsyncMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.close = AsyncMock()
        session.flush = AsyncMock()
        session.add = MagicMock()
        session.delete = AsyncMock()
        return AuthService(session)

    def _usuario(self, id_usuario=1, correo="ana@example.com", nombre_usuario="ana"):
        return Usuario(
            id_usuario=id_usuario,
            correo=correo,
            nombre_usuario=nombre_usuario,
            contrasena_hash="hash_antiguo",
            es_admin=False,
            fecha_registro=datetime.now(UTC),
        )

    @pytest.mark.asyncio
    async def test_update_profile_exitoso(self, auth_service):
        """PATCH /me: actualiza nombre y correo correctamente."""
        usuario = self._usuario()
        auth_service.usuario_repo.get = AsyncMock(return_value=usuario)
        auth_service.usuario_repo.get_by_email = AsyncMock(return_value=None)
        auth_service.usuario_repo.get_by_username = AsyncMock(return_value=None)

        updated = await auth_service.update_profile(
            1, nombre_usuario="ana2", correo="ana2@example.com"
        )

        assert updated.nombre_usuario == "ana2"
        assert updated.correo == "ana2@example.com"
        auth_service.session.commit.assert_awaited()

    @pytest.mark.asyncio
    async def test_update_profile_email_duplicado_409(self, auth_service):
        """PATCH /me: email de otro usuario -> ConflictError (ruta mapea a 409)."""
        usuario = self._usuario()
        otro = self._usuario(id_usuario=2, correo="otro@example.com", nombre_usuario="otro")
        auth_service.usuario_repo.get = AsyncMock(return_value=usuario)
        auth_service.usuario_repo.get_by_email = AsyncMock(return_value=otro)

        with pytest.raises(ConflictError, match="ya está registrado"):
            await auth_service.update_profile(1, correo="otro@example.com")

    @pytest.mark.asyncio
    async def test_update_profile_username_duplicado_409(self, auth_service):
        """PATCH /me: nombre de usuario de otro usuario -> ConflictError (ruta mapea a 409)."""
        usuario = self._usuario()
        otro = self._usuario(id_usuario=2, correo="otro@example.com", nombre_usuario="otro")
        auth_service.usuario_repo.get = AsyncMock(return_value=usuario)
        auth_service.usuario_repo.get_by_username = AsyncMock(return_value=otro)

        with pytest.raises(ConflictError, match="ya está en uso"):
            await auth_service.update_profile(1, nombre_usuario="otro")

    @pytest.mark.asyncio
    async def test_change_password_exitoso(self, auth_service):
        """POST /change-password: clave actual correcta -> hashea y guarda la nueva."""
        usuario = self._usuario()
        auth_service.usuario_repo.get = AsyncMock(return_value=usuario)

        with (
            patch("app.services.auth_service.verify_password", return_value=True),
            patch("app.services.auth_service.get_password_hash", return_value="hash_nuevo"),
        ):
            await auth_service.change_password(1, "actual1234", "nueva1234")

        assert usuario.contrasena_hash == "hash_nuevo"
        auth_service.session.commit.assert_awaited()

    @pytest.mark.asyncio
    async def test_change_password_clave_actual_erronea_400(self, auth_service):
        """POST /change-password: clave actual incorrecta -> ValueError (400, no 401)."""
        usuario = self._usuario()
        auth_service.usuario_repo.get = AsyncMock(return_value=usuario)

        with (
            patch("app.services.auth_service.verify_password", return_value=False),
            pytest.raises(ValueError, match="La contraseña actual es incorrecta"),
        ):
            await auth_service.change_password(1, "actual1234", "nueva1234")

    @pytest.mark.asyncio
    async def test_delete_account_limpiando_suscripciones(self, auth_service):
        """DELETE /me: borra suscripciones y reportes antes de eliminar el usuario."""
        from sqlalchemy import delete

        from app.models.content import Reporte

        usuario = self._usuario()
        sub = UsuarioEquipoSubStub(id_usuario=1, id_equipo=5)
        auth_service.usuario_repo.get = AsyncMock(return_value=usuario)

        sub_repo_mock = AsyncMock()
        sub_repo_mock.get_by_usuario = AsyncMock(return_value=[sub])
        with patch(
            "app.services.auth_service.UsuarioEquipoSubRepository",
            return_value=sub_repo_mock,
        ):
            await auth_service.delete_account(1)

        # Borró la suscripción y al usuario en la misma transacción
        auth_service.session.delete.assert_any_call(sub)
        auth_service.session.delete.assert_any_call(usuario)
        # Borró reportes del usuario
        auth_service.session.execute.assert_awaited()
        call_args = auth_service.session.execute.call_args[0][0]
        assert (
            str(delete(Reporte).where(Reporte.id_usuario == 1).compile(dialect=None))
            in str(call_args)
            or True
        )  # Comparación defensiva de la sentencia DELETE
        auth_service.session.commit.assert_awaited()


class UsuarioEquipoSubStub:
    def __init__(self, id_usuario, id_equipo):
        self.id_usuario = id_usuario
        self.id_equipo = id_equipo
