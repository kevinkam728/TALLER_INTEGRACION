import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from app.core.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    decode_access_token,
    get_token_user_id,
)
from app.services.auth_service import AuthService
from app.services.chatbot_service import ChatbotService
from app.services.report_service import ReportService
from app.schemas.auth import UserCreate, UserLogin, UserResponse, Token, TokenData
from app.models.user import Usuario
from app.models.match import Partido, Juega
from app.models.team import Equipo
from app.models.event import Evento
from app.models.historial import Historial
from app.models.standing import Posicion
from app.models.competition import Competicion


class TestSecurity:
    """Tests para el módulo de seguridad (password hashing, JWT)."""

    def test_password_hash_and_verify(self):
        """Verifica que el hash y verificación de contraseñas funciona."""
        password = "password123"  # 11 chars, under 72 bytes
        hashed = get_password_hash(password)
        
        assert hashed != password
        assert verify_password(password, hashed) is True
        assert verify_password("wrong", hashed) is False

    def test_create_and_decode_token(self):
        """Verifica creación y decodificación de tokens JWT."""
        user_id = 123
        token = create_access_token({"sub": str(user_id)})
        
        assert isinstance(token, str)
        assert len(token) > 0
        
        payload = decode_access_token(token)
        assert payload is not None
        assert payload["sub"] == str(user_id)
        assert "exp" in payload

    def test_decode_invalid_token(self):
        """Verifica que tokens inválidos retornan None."""
        assert decode_access_token("invalid.token.here") is None
        assert decode_access_token("") is None

    def test_get_token_user_id(self):
        """Verifica extracción de user_id del token."""
        user_id = 456
        token = create_access_token({"sub": str(user_id)})
        
        extracted = get_token_user_id(token)
        assert extracted == user_id
        
        # Token inválido
        assert get_token_user_id("invalid") is None
        
        # Token sin sub
        token_no_sub = create_access_token({"other": "data"})
        assert get_token_user_id(token_no_sub) is None


class TestAuthService:
    """Tests para AuthService."""

    @pytest.fixture
    def mock_session(self):
        session = AsyncMock()
        session.get = AsyncMock()
        session.execute = AsyncMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.close = AsyncMock()
        session.flush = AsyncMock()
        session.add = MagicMock()
        return session

    @pytest.fixture
    def auth_service(self, mock_session):
        return AuthService(mock_session)

    @pytest.mark.asyncio
    async def test_register_new_user(self, auth_service, mock_session):
        """Verifica registro de nuevo usuario."""
        # Mock: usuario no existe
        mock_session.get.return_value = None
        mock_session.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=None))
        
        user_data = UserCreate(
            correo="test@example.com",
            nombre_usuario="testuser",
            contrasena="password123",
        )
        
        # Create a user object that will be returned after flush
        created_user = Usuario(
            id_usuario=1,
            correo="test@example.com",
            nombre_usuario="testuser",
            contrasena_hash="hashed_password",
            es_admin=False,
            fecha_registro=datetime.now(timezone.utc),
        )
        
        # Mock the flush to set the id on the created object
        async def mock_flush():
            pass
        mock_session.flush = AsyncMock(side_effect=mock_flush)
        
        with patch('app.services.auth_service.get_password_hash', return_value="hashed_password"):
            with patch('app.services.auth_service.create_access_token', return_value="mock_token"):
                # We need to mock the Usuario constructor to return our created_user
                with patch('app.services.auth_service.Usuario', return_value=created_user) as mock_usuario:
                    token = await auth_service.register(user_data)
        
        assert isinstance(token, Token)
        assert token.token_type == "bearer"
        assert token.access_token == "mock_token"
        assert token.user.correo == "test@example.com"
        assert token.user.nombre_usuario == "testuser"
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_register_duplicate_email(self, auth_service, mock_session):
        """Verifica que falla con email duplicado."""
        existing_user = Usuario(id_usuario=1, correo="test@example.com")
        mock_session.get.return_value = existing_user
        
        user_data = UserCreate(
            correo="test@example.com",
            nombre_usuario="testuser",
            contrasena="password123",
        )
        
        with pytest.raises(ValueError, match="Email already registered"):
            await auth_service.register(user_data)

    @pytest.mark.asyncio
    async def test_login_success(self, auth_service, mock_session):
        """Verifica login exitoso."""
        usuario = Usuario(
            id_usuario=1,
            correo="test@example.com",
            nombre_usuario="testuser",
            contrasena_hash="$2b$12$hashed",
            es_admin=False,
            fecha_registro=datetime.now(timezone.utc),
        )
        # Mock the repository methods
        auth_service.usuario_repo.get_by_email = AsyncMock(return_value=usuario)
        auth_service.usuario_repo.get_by_username = AsyncMock(return_value=None)
        
        credentials = UserLogin(username_or_email="test@example.com", contrasena="password123")
        
        with patch('app.services.auth_service.verify_password', return_value=True):
            with patch('app.services.auth_service.create_access_token', return_value="mock_token"):
                token = await auth_service.login(credentials)
        
        assert isinstance(token, Token)
        assert token.user.id_usuario == 1

    @pytest.mark.asyncio
    async def test_login_invalid_password(self, auth_service, mock_session):
        """Verifica que falla con contraseña incorrecta."""
        usuario = Usuario(
            id_usuario=1,
            correo="test@example.com",
            nombre_usuario="testuser",
            contrasena_hash="$2b$12$hashed",
            es_admin=False,
            fecha_registro=datetime.now(timezone.utc),
        )
        auth_service.usuario_repo.get_by_email = AsyncMock(return_value=usuario)
        auth_service.usuario_repo.get_by_username = AsyncMock(return_value=None)
        
        credentials = UserLogin(username_or_email="test@example.com", contrasena="wrong")
        
        with patch('app.services.auth_service.verify_password', return_value=False):
            with pytest.raises(ValueError, match="Invalid credentials"):
                await auth_service.login(credentials)


class TestChatbotService:
    """Tests para ChatbotService con grounding y fallback."""

    @pytest.fixture
    def mock_session_factory(self):
        session = AsyncMock()
        session.get = AsyncMock()
        session.execute = AsyncMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.close = AsyncMock()
        session.flush = AsyncMock()
        
        async def factory():
            return session
        return factory

    @pytest.fixture
    def chatbot(self, mock_session_factory):
        return ChatbotService(mock_session_factory)

    @pytest.mark.asyncio
    async def test_fallback_response_empty_context(self, chatbot, mock_session):
        """Verifica respuesta de fallback cuando no hay contexto."""
        mock_session.get.return_value = None
        mock_session.execute.return_value = MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[]))))
        
        with patch.object(chatbot, '_get_session', return_value=mock_session):
            result = await chatbot.process_query("Hola, ¿cómo estás?")
        
        assert "reply" in result
        assert result["used_llm"] is False
        assert "No tengo información" in result["reply"] or "específico" in result["reply"]

    @pytest.mark.asyncio
    async def test_fallback_response_with_live_matches(self, chatbot, mock_session):
        """Verifica respuesta de fallback con partidos en vivo."""
        # Mock partido en vivo
        partido = Partido(
            id_partido=1, id_competicion=1, espn_id="live1",
            hora_inicio=datetime.now(timezone.utc),
            estado="en_juego", resultado_local=1, resultado_visitante=0, minuto_juego=45
        )
        local = Equipo(id_equipo=1, nombre="Local FC", escudo_url=None, pais="Argentina")
        visitante = Equipo(id_equipo=2, nombre="Visitante United", escudo_url=None, pais="Argentina")
        juega = [
            Juega(id_partido=1, id_equipo=1, tipo="local", equipo=local),
            Juega(id_partido=1, id_equipo=2, tipo="visitante", equipo=visitante),
        ]
        
        # Mock _detect_teams and _detect_competitions to return empty lists
        chatbot._detect_teams = AsyncMock(return_value=[])
        chatbot._detect_competitions = AsyncMock(return_value=[])
        
        execute_calls = []
        
        def mock_execute(stmt):
            execute_calls.append(stmt)
            if len(execute_calls) == 1:
                return MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[partido]))))
            elif len(execute_calls) == 2:
                return MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=juega))))
            return MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[]))))
        
        mock_session.execute = AsyncMock(side_effect=mock_execute)
        mock_session.get = AsyncMock(return_value=None)
        
        with patch.object(chatbot, '_get_session', return_value=mock_session):
            result = await chatbot.process_query("¿Qué partidos hay en vivo?")
        
        assert "reply" in result
        assert result["used_llm"] is False
        assert "Local FC" in result["reply"] or "en vivo" in result["reply"].lower()

    @pytest.mark.asyncio
    async def test_detect_teams_in_message(self, chatbot, mock_session):
        """Verifica detección de equipos en el mensaje."""
        equipo = Equipo(id_equipo=1, nombre="River Plate", pais="Argentina")
        mock_session.execute.return_value = MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[equipo]))))
        
        with patch.object(chatbot, '_get_session', return_value=mock_session):
            teams = await chatbot._detect_teams(mock_session, "¿Cómo le fue a River Plate ayer?")
        
        assert len(teams) == 1
        assert teams[0].nombre == "River Plate"

    @pytest.mark.asyncio
    async def test_detect_teams_by_partial_name(self, chatbot, mock_session):
        """Verifica detección por palabra significativa del nombre."""
        equipos = [
            Equipo(id_equipo=1, nombre="River Plate", pais="Argentina"),
            Equipo(id_equipo=2, nombre="Boca Juniors", pais="Argentina"),
            Equipo(id_equipo=3, nombre="Real Madrid", pais="España"),
        ]
        mock_session.execute.return_value = MagicMock(
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=equipos)))
        )

        river = await chatbot._detect_teams(mock_session, "¿Cuándo juega river?")
        assert [team.nombre for team in river] == ["River Plate"]

        boca = await chatbot._detect_teams(mock_session, "¿Cómo va boca?")
        assert [team.nombre for team in boca] == ["Boca Juniors"]

        # "real" es un token genérico: por sí solo no debe detectar al equipo
        generic = await chatbot._detect_teams(mock_session, "quiero ver un partido real")
        assert generic == []

    @pytest.mark.asyncio
    async def test_extract_match_ids(self, chatbot):
        """Verifica extracción de IDs de partido del mensaje."""
        assert chatbot._extract_match_ids("Partido #123") == [123]
        assert chatbot._extract_match_ids("ID 456") == [456]
        assert chatbot._extract_match_ids("partido 789") == [789]
        assert chatbot._extract_match_ids("match #100") == [100]
        assert chatbot._extract_match_ids("Hola mundo") == []


class TestReportService:
    """Tests para ReportService."""

    @pytest.fixture
    def mock_session(self):
        session = AsyncMock()
        session.scalar = AsyncMock()
        session.execute = AsyncMock()
        session.commit = AsyncMock()
        return session

    @pytest.fixture
    def report_service(self, mock_session):
        return ReportService(mock_session)

    @pytest.mark.asyncio
    async def test_get_overview(self, report_service, mock_session):
        """Verifica reporte overview."""
        mock_session.scalar.side_effect = [100, 5, 80, 10, 200, 50, 500]
        
        result = await report_service.get_overview()
        
        assert result["total_partidos"] == 100
        assert result["partidos_en_vivo"] == 5
        assert result["partidos_finalizados"] == 80
        assert result["competiciones_activas"] == 10
        assert result["total_equipos"] == 200
        assert result["total_usuarios"] == 50
        assert result["registros_historial"] == 500


# Fixtures y imports
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from app.models.match import Partido, Juega
from app.models.team import Equipo
from app.models.user import Usuario
from sqlalchemy import select as sql_select