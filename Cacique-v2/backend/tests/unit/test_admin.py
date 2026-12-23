"""Tests unitarios del panel de administracion (sin red ni BD real)."""

import asyncio
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.api.dependencies import get_current_admin_user, require_admin
from app.api.routes.admin import delete_user, update_user
from app.core.config import settings
from app.core.exceptions import ExternalAPIError, NotFoundError, ValidationError
from app.models.user import Usuario
from app.schemas.admin import (
    BackupFileInfo,
    ReporteModeracionDTO,
    UsuarioAdminDTO,
    UsuarioUpdateDTO,
)
from app.services.admin_backups import AdminBackupsService
from app.services.admin_moderation import AdminModerationService
from app.services.admin_system import AdminSystemService
from app.services.admin_users import AdminUsersService


def _run(coro):
    """Ejecuta una corrutina creando un event loop limpio (evita problemas de pytest-asyncio en Windows)."""
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# require_admin
# ---------------------------------------------------------------------------


class TestRequireAdmin:
    """Tests de la dependency require_admin."""

    def test_require_admin_es_get_current_admin_user(self):
        """require_admin es el mismo objeto que get_current_admin_user."""
        assert require_admin is get_current_admin_user

    def test_require_admin_usuario_comun_403(self):
        """Usuario comun sin rol admin -> 403."""
        usuario_comun = Usuario(
            id_usuario=1,
            correo="a@x.com",
            nombre_usuario="a",
            contrasena_hash="hash",
            es_admin=False,
            activo=True,
        )
        with pytest.raises(Exception) as exc:
            _run(get_current_admin_user(usuario_comun))
        from fastapi import HTTPException

        assert isinstance(exc.value, HTTPException)
        assert exc.value.status_code == 403

    def test_require_admin_admin_200(self):
        """Usuario admin -> 200 (retorna el usuario)."""
        admin = Usuario(
            id_usuario=2,
            correo="b@x.com",
            nombre_usuario="b",
            contrasena_hash="hash",
            es_admin=True,
            activo=True,
        )
        resultado = _run(get_current_admin_user(admin))
        assert resultado.id_usuario == 2


# ---------------------------------------------------------------------------
# AdminUsersService (guardrails)
# ---------------------------------------------------------------------------


class TestAdminUsersService:
    """Tests de guardrails de usuarios (sin BD real)."""

    def _service(self):
        session = AsyncMock()
        return AdminUsersService(session), session

    def test_delete_user_retorna_true(
        self,
    ):
        """delete_user elimina y retorna True cuando el usuario existe."""
        service, session = self._service()
        admin = Usuario(
            id_usuario=1,
            correo="a@x.com",
            nombre_usuario="a",
            contrasena_hash="hash",
            es_admin=True,
            activo=True,
        )
        session.get = AsyncMock(return_value=admin)
        session.delete = AsyncMock()
        session.commit = AsyncMock()

        ok = _run(service.delete_user(1))
        assert ok is True

    def test_get_user_retorna_none_inexistente(self):
        """get_user retorna None para usuario inexistente."""
        service, session = self._service()
        session.get = AsyncMock(return_value=None)

        resultado = _run(service.get_user(999))
        assert resultado is None

    # ------------------------------------------------------------------ #
    # Guardrails: degradar / eliminar admin inactivo con 1 admin activo
    # ------------------------------------------------------------------ #

    def _mock_service(self, admin_activos=1, usuario=None, update_retorno=None, delete_retorno=True):
        """Retorna (service_mock, session) con AdminUsersService parcheado."""
        session = AsyncMock()
        service_mock = AsyncMock()
        service_mock.count_admins_activos = AsyncMock(return_value=admin_activos)
        service_mock.get_user = AsyncMock(return_value=usuario)
        service_mock.update_user = AsyncMock(return_value=update_retorno)
        service_mock.delete_user = AsyncMock(return_value=delete_retorno)
        return service_mock, session

    def test_degradar_admin_inactivo_solo_1_admin_activo_permitido(self):
        """Se puede quitar el rol a un admin inactivo aunque quede un solo admin activo."""
        import app.api.routes.admin as mod

        usuario = Usuario(
            id_usuario=5,
            correo="inactivo@x.com",
            nombre_usuario="inactivo",
            contrasena_hash="hash",
            es_admin=True,
            activo=False,
        )
        service_mock, session = self._mock_service(admin_activos=1, usuario=usuario, update_retorno=usuario)
        current_user = Usuario(
            id_usuario=1,
            correo="admin@x.com",
            nombre_usuario="admin",
            contrasena_hash="hash",
            es_admin=True,
            activo=True,
        )

        with patch.object(mod, "AdminUsersService", return_value=service_mock):
            resultado = _run(
                update_user(
                    user_id=5,
                    data=UsuarioUpdateDTO(es_admin=False),
                    current_user=current_user,
                    session=session,
                )
            )

        assert resultado.mensaje == "Usuario actualizado correctamente"
        service_mock.count_admins_activos.assert_awaited_once()
        service_mock.update_user.assert_awaited_once_with(5, False, None)

    def test_no_degradar_admin_activo_solo_1_admin_activo_409(self):
        """No se puede quitar el rol al unico admin activo (guardrail sigue vigente)."""
        import app.api.routes.admin as mod

        from fastapi import HTTPException

        usuario = Usuario(
            id_usuario=5,
            correo="activo@x.com",
            nombre_usuario="activo",
            contrasena_hash="hash",
            es_admin=True,
            activo=True,
        )
        service_mock, session = self._mock_service(admin_activos=1, usuario=usuario)
        current_user = Usuario(
            id_usuario=1,
            correo="otro@x.com",
            nombre_usuario="otro",
            contrasena_hash="hash",
            es_admin=True,
            activo=True,
        )

        with patch.object(mod, "AdminUsersService", return_value=service_mock):
            with pytest.raises(HTTPException) as exc:
                _run(
                    update_user(
                        user_id=5,
                        data=UsuarioUpdateDTO(es_admin=False),
                        current_user=current_user,
                        session=session,
                    )
                )

        assert exc.value.status_code == 409
        service_mock.count_admins_activos.assert_awaited_once()
        service_mock.update_user.assert_not_awaited()

    def test_eliminar_admin_inactivo_solo_1_admin_activo_permitido(self):
        """Se puede eliminar un admin inactivo aunque quede un solo admin activo."""
        import app.api.routes.admin as mod

        usuario = Usuario(
            id_usuario=5,
            correo="inactivo@x.com",
            nombre_usuario="inactivo",
            contrasena_hash="hash",
            es_admin=True,
            activo=False,
        )
        service_mock, session = self._mock_service(admin_activos=1, usuario=usuario, delete_retorno=True)
        current_user = Usuario(
            id_usuario=1,
            correo="admin@x.com",
            nombre_usuario="admin",
            contrasena_hash="hash",
            es_admin=True,
            activo=True,
        )

        with patch.object(mod, "AdminUsersService", return_value=service_mock):
            resultado = _run(
                delete_user(
                    user_id=5,
                    current_user=current_user,
                    session=session,
                )
            )

        assert resultado.mensaje == "Cuenta eliminada correctamente"
        service_mock.count_admins_activos.assert_not_awaited()
        service_mock.delete_user.assert_awaited_once_with(5)


# ---------------------------------------------------------------------------
# AdminBackupsService (validacion anti path-traversal)
# ---------------------------------------------------------------------------


class TestAdminBackups:
    """Tests de validacion de archivos de backup."""

    def _svc(self):
        return AdminBackupsService(backups_dir=MagicMock())

    def test_path_traversal_rechazado(self):
        """../etc/passwd debe rechazarse."""
        svc = self._svc()
        with pytest.raises(ExternalAPIError):
            svc._validar_filename("../etc/passwd")

    def test_nombre_valido(self):
        """Un nombre simple es valido."""
        svc = self._svc()
        svc._validar_filename("backup_20260101.sql")  # no raise

    def test_extension_no_permitida(self):
        """Extensiones no permitidas se rechazan."""
        svc = self._svc()
        with pytest.raises(ExternalAPIError):
            svc._validar_filename("backup.exe")

    def test_pg_dump_no_instalado(self):
        """Si pg_dump no existe, crear_respaldo lanza ExternalAPIError."""
        import shutil

        svc = AdminBackupsService()
        with patch.object(shutil, "which", return_value=None):
            with pytest.raises(ExternalAPIError):
                _run(svc.crear_respaldo())

    def test_listar_retorna_tamano_bytes_sin_enye(self):
        """listar() expone tamano_bytes (sin enye) para cada archivo en disco."""
        import app.services.admin_backups as mod

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            archivo = tmp_path / "backup_20261221_185504.sql"
            archivo.write_bytes(b"contenido de respaldo de prueba")

            svc = AdminBackupsService(backups_dir=tmp_path)
            archivos = svc.listar()

        assert len(archivos) == 1
        assert archivos[0]["nombre"] == "backup_20261221_185504.sql"
        assert archivos[0]["tamano_bytes"] == len(b"contenido de respaldo de prueba")
        assert "tamaño_bytes" not in archivos[0]


# ---------------------------------------------------------------------------
# AdminModerationService (transiciones de estado)
# ---------------------------------------------------------------------------


class TestAdminModeration:
    """Tests de transiciones de estado en moderacion."""

    def _service(self):
        session = AsyncMock()
        return AdminModerationService(session), session

    def test_transicion_pendiente_a_resuelto(self):
        """Pendiente -> resuelto guarda nota_admin y resuelto_at."""
        service, session = self._service()
        reporte = MagicMock()
        reporte.estado = "pendiente"
        reporte.nota_admin = None
        reporte.resuelto_por = None
        reporte.resuelto_at = None
        session.get = AsyncMock(return_value=reporte)
        session.commit = AsyncMock()
        session.refresh = AsyncMock()

        _run(
            service.actualizar_estado(
                id_reporte=1, estado="resuelto", nota_admin="Arreglado", id_admin=5
            )
        )
        assert reporte.estado == "resuelto"
        assert reporte.nota_admin == "Arreglado"
        assert reporte.resuelto_por == 5
        assert reporte.resuelto_at is not None

    def test_no_existe_lanza_notfound(self):
        """Reporte inexistente lanza NotFoundError (-> 404 en la ruta)."""
        service, session = self._service()
        session.get = AsyncMock(return_value=None)

        with pytest.raises(NotFoundError):
            _run(
                service.actualizar_estado(id_reporte=999, estado="resuelto", nota_admin="x", id_admin=5)
            )

    def test_crear_reporte_estado_inicial_pendiente(self):
        """crear_reporte fuerza estado pendiente e id_usuario del token."""
        service, session = self._service()
        session.add = MagicMock()
        session.flush = AsyncMock()
        session.commit = AsyncMock()

        async def _refresh(reporte):
            reporte.id_reporte = 1
        session.refresh = AsyncMock(side_effect=_refresh)

        reporte = _run(
            service.crear_reporte(
                id_usuario=7, tipo="mejora", referencia=None, descripcion="Texto de prueba"
            )
        )
        assert reporte.estado == "pendiente"
        assert reporte.id_usuario == 7
        assert reporte.tipo == "mejora"
        assert reporte.descripcion == "Texto de prueba"
        session.add.assert_called_once()
        session.commit.assert_awaited_once()

    def test_actualizar_estado_invalido_lanza_validationerror(self):
        """Estado no permitido lanza ValidationError (-> 400 en la ruta)."""
        service, session = self._service()
        session.get = AsyncMock(return_value=None)

        with pytest.raises(ValidationError):
            _run(
                service.actualizar_estado(
                    id_reporte=1, estado="estado_inexistente", nota_admin="x", id_admin=5
                )
            )

    def test_actualizar_estado_resuelto_completa_campos(self):
        """Estado cerrado (resuelto) setea resuelto_at y resuelto_por."""
        service, session = self._service()
        reporte = MagicMock()
        reporte.estado = "pendiente"
        reporte.nota_admin = None
        reporte.resuelto_por = None
        reporte.resuelto_at = None
        session.get = AsyncMock(return_value=reporte)
        session.commit = AsyncMock()
        session.refresh = AsyncMock()

        _run(
            service.actualizar_estado(
                id_reporte=1, estado="resuelto", nota_admin="Hecho", id_admin=9
            )
        )
        assert reporte.estado == "resuelto"
        assert reporte.nota_admin == "Hecho"
        assert reporte.resuelto_por == 9
        assert reporte.resuelto_at is not None

    def test_actualizar_estado_rechazado_completa_campos(self):
        """Estado cerrado (rechazado) setea resuelto_at y resuelto_por."""
        service, session = self._service()
        reporte = MagicMock()
        reporte.estado = "pendiente"
        reporte.nota_admin = None
        reporte.resuelto_por = None
        reporte.resuelto_at = None
        session.get = AsyncMock(return_value=reporte)
        session.commit = AsyncMock()
        session.refresh = AsyncMock()

        _run(
            service.actualizar_estado(
                id_reporte=1, estado="rechazado", nota_admin="No aplica", id_admin=9
            )
        )
        assert reporte.estado == "rechazado"
        assert reporte.resuelto_at is not None
        assert reporte.resuelto_por == 9

    def test_actualizar_estado_reabrir_limpia_campos(self):
        """Estado no cerrado (pendiente/en_revision) limpia resuelto_at y resuelto_por."""
        service, session = self._service()
        reporte = MagicMock()
        reporte.estado = "resuelto"
        reporte.nota_admin = "Nota previa"
        reporte.resuelto_por = 9
        reporte.resuelto_at = datetime.now(UTC)
        session.get = AsyncMock(return_value=reporte)
        session.commit = AsyncMock()
        session.refresh = AsyncMock()

        _run(
            service.actualizar_estado(
                id_reporte=1, estado="pendiente", nota_admin=None, id_admin=9
            )
        )
        assert reporte.estado == "pendiente"
        assert reporte.resuelto_at is None
        assert reporte.resuelto_por is None


# ---------------------------------------------------------------------------
# Schemas: no exponen secretos
# ---------------------------------------------------------------------------


class TestSchemasSinSecretos:
    """Verifica que ningún schema admin exponga password_hash, chat_id completo ni secretos."""

    def test_usuario_admin_dto_sin_hash(self):
        dto = UsuarioAdminDTO(
            id_usuario=1,
            correo="a@x.com",
            nombre_usuario="a",
            es_admin=True,
            activo=True,
            telegram_vinculado=True,
        )
        data = dto.model_dump()
        assert "contrasena_hash" not in data
        assert "password_hash" not in data
        assert "chat_id_telegram" not in data
        assert data["telegram_vinculado"] is True

    def test_backup_file_info_solo_metadata(self):
        info = BackupFileInfo(
            nombre="backup_20260101.sql",
            fecha="2026-01-01T00:00:00Z",
            tamano_bytes=1234,
        )
        data = info.model_dump()
        assert set(data.keys()) == {"nombre", "fecha", "tamano_bytes"}

    def test_reporte_moderacion_dto_campos_permitidos(self):
        dto = ReporteModeracionDTO(
            id_reporte=1,
            id_usuario=5,
            tipo="fallo",
            referencia=None,
            descripcion="Algo fallo",
            estado="pendiente",
            nota_admin=None,
            creado_at=datetime.now(UTC),
            resuelto_at=None,
            resuelto_por=None,
        )
        data = dto.model_dump()
        assert "contrasena_hash" not in data
        assert "chat_id_telegram" not in data
        assert data["tipo"] == "fallo"


# ---------------------------------------------------------------------------
# AdminSystemService (KPIs y estado con deps mockeadas)
# ---------------------------------------------------------------------------


class TestAdminSystem:
    """Tests de KPIs y estado del sistema con dependencias mockeadas."""

    def _service(self):
        session = AsyncMock()
        return AdminSystemService(session), session

    def test_kpis_valores_por_defecto(self):
        """KPIs retorna ceros cuando no hay datos (y sin backups en disco)."""
        service, session = self._service()
        session.scalar = AsyncMock(return_value=None)

        with patch("app.services.admin_backups.AdminBackupsService.listar", return_value=[]):
            data = _run(service.kpis())
        assert data["usuarios_totales"] == 0
        assert data["partidos_hoy"] == 0
        assert data["eventos_recientes_24h"] == 0
        assert data["ultimo_backup"] is None

    def test_kpis_expoe_ultimo_backup_con_tamano_bytes(self):
        """Cuando hay un archivo de backup en disco, ultimo_backup expone tamano_bytes (sin enye)."""
        service, session = self._service()
        session.scalar = AsyncMock(return_value=None)

        backup_fake = {
            "nombre": "backup_20261221_185504.sql",
            "fecha": "2026-12-21T18:55:05.199078+00:00",
            "tamano_bytes": 5667495,
        }
        with patch(
            "app.services.admin_backups.AdminBackupsService.listar",
            return_value=[backup_fake],
        ):
            data = _run(service.kpis())
        assert data["ultimo_backup"] == backup_fake
        assert data["ultimo_backup"]["tamano_bytes"] == 5667495
        assert "tamaño_bytes" not in data["ultimo_backup"]

    def test_system_status_estructurado(self):
        """system_status retorna subsistemas, partidos_por_estado, etc."""
        service, session = self._service()
        session.scalar = AsyncMock(return_value=None)
        # Mock de session.execute para get_pending_enrichment_candidates
        mock_result = MagicMock()
        mock_result.scalars = MagicMock(return_value=mock_result)
        mock_result.all = MagicMock(return_value=[])
        session.execute = AsyncMock(return_value=mock_result)
        with patch("app.services.admin_system.ws_manager") as ws_mock:
            ws_mock.get_total_connections.return_value = 3
            data = _run(service.system_status())
        assert "subsistemas" in data
        assert "partidos_por_estado" in data
        assert "backlog_enriquecimiento" in data
        assert "suscripciones_telegram" in data
        assert "flags_config" in data
        nombres = [s["nombre"] for s in data["subsistemas"]]
        assert "espn_api" in nombres
        assert "apscheduler" in nombres
        assert "telegram_bot" in nombres


# ---------------------------------------------------------------------------
# AdminBackupsService: pg_dump nativo + fallback docker exec
# ---------------------------------------------------------------------------


class TestAdminBackupsCrearRespaldo:
    """Tests de creacion de respaldo: nativo, fallback docker y errores."""

    def _svc(self, tmp_path: Path) -> AdminBackupsService:
        return AdminBackupsService(backups_dir=tmp_path)

    def _fake_completed_process(self, returncode=0, stdout=b"", stderr=b""):
        """Simula subprocess.CompletedProcess (stdout/stderr son bytes)."""
        cp = MagicMock()
        cp.returncode = returncode
        cp.stdout = stdout
        cp.stderr = stderr
        return cp

    def _fake_to_thread(self, cp: MagicMock):
        """Simula asyncio.to_thread: ejecuta la funcion pasada y retorna su resultado."""

        async def _to_thread(func, *args, **kwargs):
            return func(*args, **kwargs)

        return _to_thread

    # ------------------------------------------------------------------ #
    # Prioridad 1: pg_dump nativo
    # ------------------------------------------------------------------ #
    def test_prioriza_pg_dump_nativo_cuando_esta_disponible(self):
        """Si pg_dump nativo existe, se usa (no se intenta docker)."""
        import app.services.admin_backups as mod

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            svc = self._svc(tmp_path)

            # Fijar timestamp para predecir el nombre del archivo final
            class FakeDateTime:
                @classmethod
                def now(cls, _tz):
                    return cls()

                def strftime(self, fmt):
                    return "20260101_000000"

            archivo_final = svc.backups_dir / "backup_20260101_000000.sql"
            archivo_final.write_bytes(b"contenido de respaldo nativo")

            llamada = {"cmd": None}

            cp = self._fake_completed_process(returncode=0, stdout=b"", stderr=b"")

            def fake_subprocess_run(cmd, env=None, capture_output=None, timeout=None, **kwargs):
                llamada["cmd"] = list(cmd)
                return cp

            async def fake_to_thread(func, *args, **kwargs):
                return func(*args, **kwargs)

            with (
                patch.object(mod, "datetime", FakeDateTime),
                patch.object(
                    shutil,
                    "which",
                    side_effect=lambda x: "/usr/bin/pg_dump" if x == "pg_dump" else None,
                ),
                patch.object(mod.subprocess, "run", side_effect=fake_subprocess_run),
                patch.object(mod.asyncio, "to_thread", side_effect=fake_to_thread),
            ):
                resultado = _run(svc.crear_respaldo())

            cmd = llamada["cmd"]
            assert "-h" in cmd
            assert "-f" in cmd
            assert str(archivo_final) in cmd
            assert resultado["tamano_bytes"] == len(b"contenido de respaldo nativo")
            assert "checksum_sha256" in resultado

    # ------------------------------------------------------------------ #
    # Prioridad 2: fallback docker exec
    # ------------------------------------------------------------------ #
    def test_fallback_docker_exec_genera_archivo_con_bytes_validos(self):
        """Falta pg_dump, hay docker y contenedor running -> genera archivo real con bytes."""
        import app.services.admin_backups as mod

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            svc = self._svc(tmp_path)

            contenido_backup = b"-- PostgreSQL database dump\n--\n"

            # docker ps -> contenedor running
            cp_ps = self._fake_completed_process(returncode=0, stdout=b"Up 2 hours", stderr=b"")
            # docker exec pg_dump -> stdout con bytes del backup
            cp_exec = self._fake_completed_process(
                returncode=0, stdout=contenido_backup, stderr=b""
            )

            llamadas = {"cmds": [], "envs": []}

            def fake_subprocess_run(cmd, env=None, capture_output=None, timeout=None, **kwargs):
                llamadas["cmds"].append(list(cmd))
                llamadas["envs"].append(env)
                # Reconocer "docker ps" independientemente de la ruta del binario docker
                if len(cmd) > 1 and cmd[1] == "ps":
                    return cp_ps
                return cp_exec

            async def fake_to_thread(func, *args, **kwargs):
                return func(*args, **kwargs)

            with (
                patch.object(
                    shutil,
                    "which",
                    side_effect=lambda x: "/usr/bin/docker" if x == "docker" else None,
                ),
                patch.object(mod.subprocess, "run", side_effect=fake_subprocess_run),
                patch.object(mod.asyncio, "to_thread", side_effect=fake_to_thread),
            ):
                resultado = _run(svc.crear_respaldo())

            # Verifica que se invocó docker exec con pg_dump y sin -h ni -p externos
            cmd_exec = llamadas["cmds"][1]
            assert Path(cmd_exec[0]).name == "docker"
            assert cmd_exec[1] == "exec"
            assert settings.backup_docker_container in cmd_exec
            assert "pg_dump" in cmd_exec
            assert "-h" not in cmd_exec
            assert "-p" not in cmd_exec
            # La contraseña NO viaja en argv (seguridad)
            assert not any(c.startswith("PGPASSWORD=") for c in cmd_exec)
            # La contraseña viaja solo via variable de entorno PGPASSWORD
            assert llamadas["envs"][1].get("PGPASSWORD") == "cacique"

            # Archivo real creado en el directorio temporal
            archivos = list(tmp_path.iterdir())
            assert len(archivos) == 1
            archivo = archivos[0]
            assert archivo.name.startswith("backup_")
            assert archivo.suffix == ".sql"
            contenido = archivo.read_bytes()
            assert contenido == contenido_backup
            assert resultado["tamano_bytes"] == len(contenido_backup)
            assert "checksum_sha256" in resultado

    # ------------------------------------------------------------------ #
    # Errores: no hay pg_dump ni docker
    # ------------------------------------------------------------------ #
    def test_no_pg_dump_ni_docker_retorna_error_controlado(self):
        """No existen ni pg_dump ni docker -> ExternalAPIError con mensaje claro en espanol."""

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            svc = self._svc(tmp_path)

            with patch.object(shutil, "which", return_value=None):
                with pytest.raises(ExternalAPIError) as exc:
                    _run(svc.crear_respaldo())
            assert "pg_dump" in str(exc.value)
            assert "Docker" in str(exc.value)
            # No dejo archivos temporales
            assert list(tmp_path.iterdir()) == []

    # ------------------------------------------------------------------ #
    # Docker contenedor no running
    # ------------------------------------------------------------------ #
    def test_docker_contenedor_no_running_retorna_error_503(self):
        """Docker existe pero cacique-db no esta corriendo -> error claro en espanol."""
        import app.services.admin_backups as mod

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            svc = self._svc(tmp_path)

            cp_ps = self._fake_completed_process(
                returncode=0, stdout=b"Exited (0) 3 minutes ago", stderr=b""
            )

            def fake_subprocess_run(cmd, env=None, capture_output=None, timeout=None, **kwargs):
                if len(cmd) > 1 and cmd[1] == "ps":
                    return cp_ps
                raise AssertionError("docker exec no deberia invocarse")

            async def fake_to_thread(func, *args, **kwargs):
                return func(*args, **kwargs)

            with (
                patch.object(
                    shutil,
                    "which",
                    side_effect=lambda x: "/usr/bin/docker" if x == "docker" else None,
                ),
                patch.object(mod.subprocess, "run", side_effect=fake_subprocess_run),
                patch.object(mod.asyncio, "to_thread", side_effect=fake_to_thread),
            ):
                with pytest.raises(ExternalAPIError) as exc:
                    _run(svc.crear_respaldo())
            assert "no esta corriendo" in str(exc.value)
            assert "cacique-db" in str(exc.value)
            assert list(tmp_path.iterdir()) == []

    # ------------------------------------------------------------------ #
    # docker exec falla / 0 bytes -> no deja archivos corruptos
    # ------------------------------------------------------------------ #
    def test_docker_exec_falla_no_deja_archivo_corrupto(self):
        """pg_dump en contenedor retorna error -> ExternalAPIError y no deja archivos temporales."""
        import app.services.admin_backups as mod

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            svc = self._svc(tmp_path)

            cp_ps = self._fake_completed_process(returncode=0, stdout=b"Up 2 hours", stderr=b"")
            cp_exec = self._fake_completed_process(
                returncode=1, stdout=b"", stderr=b"pg_dump: error: connection failed"
            )

            def fake_subprocess_run(cmd, env=None, capture_output=None, timeout=None, **kwargs):
                if len(cmd) > 1 and cmd[1] == "ps":
                    return cp_ps
                return cp_exec

            async def fake_to_thread(func, *args, **kwargs):
                return func(*args, **kwargs)

            with (
                patch.object(
                    shutil,
                    "which",
                    side_effect=lambda x: "/usr/bin/docker" if x == "docker" else None,
                ),
                patch.object(mod.subprocess, "run", side_effect=fake_subprocess_run),
                patch.object(mod.asyncio, "to_thread", side_effect=fake_to_thread),
            ):
                with pytest.raises(ExternalAPIError):
                    _run(svc.crear_respaldo())
            assert list(tmp_path.iterdir()) == []

    # ------------------------------------------------------------------ #
    # No se filtra la contraseña en mensajes de error
    # ------------------------------------------------------------------ #
    def test_no_filtra_contrasena_en_error(self):
        """El stderr de pg_dump que contenga PGPASSWORD se sanitiza antes de devolver."""
        import app.services.admin_backups as mod

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            svc = self._svc(tmp_path)

            cp_ps = self._fake_completed_process(returncode=0, stdout=b"Up 2 hours", stderr=b"")
            cp_exec = self._fake_completed_process(
                returncode=1,
                stdout=b"",
                stderr=b"pg_dump: error: PGPASSWORD=mi_secreto connection failed",
            )

            def fake_subprocess_run(cmd, env=None, capture_output=None, timeout=None, **kwargs):
                if len(cmd) > 1 and cmd[1] == "ps":
                    return cp_ps
                return cp_exec

            async def fake_to_thread(func, *args, **kwargs):
                return func(*args, **kwargs)

            with (
                patch.object(
                    shutil,
                    "which",
                    side_effect=lambda x: "/usr/bin/docker" if x == "docker" else None,
                ),
                patch.object(mod.subprocess, "run", side_effect=fake_subprocess_run),
                patch.object(mod.asyncio, "to_thread", side_effect=fake_to_thread),
            ):
                with pytest.raises(ExternalAPIError) as exc:
                    _run(svc.crear_respaldo())
            detalle = str(exc.value)
            assert "mi_secreto" not in detalle
            assert "PGPASSWORD=***" in detalle
