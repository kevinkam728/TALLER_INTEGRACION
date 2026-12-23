"""Tests de integración del flujo de reportes y sugerencias de mejora.

Cubre:
- POST /api/reports (creación por usuario autenticado activo)
- GET /api/reports/me (reportes propios, paginación)
- PATCH /api/admin/reports/{id} (moderación por admin)
- GET /api/admin/reports (listado de moderación con conteo por estado)

Usa BD real a través de `db_session` (se saltea si no hay BD disponible).
"""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from app.core.security import create_access_token
from app.main import app
from app.models.user import Usuario
from app.repositories.user import UsuarioRepository


@pytest.fixture
async def client():
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac


async def _crear_usuario(session, correo, nombre_usuario, es_admin=False, activo=True):
    repo = UsuarioRepository(session)
    usuario = Usuario(
        correo=correo,
        nombre_usuario=nombre_usuario,
        contrasena_hash="hash",
        es_admin=es_admin,
        activo=activo,
    )
    session.add(usuario)
    await session.flush()
    await session.refresh(usuario)
    return usuario


def _token(usuario_id: int) -> str:
    return create_access_token({"sub": str(usuario_id)})


@pytest.mark.asyncio
class TestReportesUsuario:
    """Flujo de usuario: crear reportes y ver los propios."""

    async def test_crear_reporte_sin_auth_401(self, client: AsyncClient):
        response = await client.post(
            "/api/reports",
            json={"tipo": "fallo", "descripcion": "Algo falla"},
        )
        assert response.status_code == 401

    async def test_crear_reporte_usuario_inactivo_403(
        self, client: AsyncClient, db_session
    ):
        usuario = await _crear_usuario(
            db_session, "inactivo@x.com", "inactivo", es_admin=False, activo=False
        )
        await db_session.commit()
        response = await client.post(
            "/api/reports",
            json={"tipo": "fallo", "descripcion": "Algo falla"},
            headers={"Authorization": f"Bearer {_token(usuario.id_usuario)}"},
        )
        assert response.status_code == 403

    async def test_crear_reporte_y_mejora_201(self, client: AsyncClient, db_session):
        usuario = await _crear_usuario(
            db_session, "usuario@x.com", "usuario", es_admin=False, activo=True
        )
        await db_session.commit()

        # Reporte tipo fallo
        response = await client.post(
            "/api/reports",
            json={"tipo": "fallo", "descripcion": "  Un fallo en la app  "},
            headers={"Authorization": f"Bearer {_token(usuario.id_usuario)}"},
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["estado"] == "pendiente"
        assert data["id_usuario"] == usuario.id_usuario
        assert data["tipo"] == "fallo"
        assert data["descripcion"] == "Un fallo en la app"  # strip aplicado
        id_reporte = data["id_reporte"]

        # Mejora tipo sugerencia
        response2 = await client.post(
            "/api/reports",
            json={"tipo": "sugerencia", "descripcion": "Mejora de UI"},
            headers={"Authorization": f"Bearer {_token(usuario.id_usuario)}"},
        )
        assert response2.status_code == 201, response2.text
        assert response2.json()["estado"] == "pendiente"
        assert response2.json()["id_usuario"] == usuario.id_usuario

    async def test_crear_reporte_tipo_invalido_400(
        self, client: AsyncClient, db_session
    ):
        usuario = await _crear_usuario(
            db_session, "valido@x.com", "valido", es_admin=False, activo=True
        )
        await db_session.commit()
        response = await client.post(
            "/api/reports",
            json={"tipo": "tipo_inexistente", "descripcion": "Algo"},
            headers={"Authorization": f"Bearer {_token(usuario.id_usuario)}"},
        )
        assert response.status_code == 400

    async def test_crear_reporte_descripcion_vacia_400(
        self, client: AsyncClient, db_session
    ):
        usuario = await _crear_usuario(
            db_session, "vac@x.com", "vac", es_admin=False, activo=True
        )
        await db_session.commit()
        for descripcion in ["", "   ", None]:
            payload = {"tipo": "fallo", "descripcion": descripcion}
            if descripcion is None:
                payload = {"tipo": "fallo"}  # campo omitido -> Pydantic 422
            response = await client.post(
                "/api/reports",
                json=payload,
                headers={"Authorization": f"Bearer {_token(usuario.id_usuario)}"},
            )
            assert response.status_code in (400, 422), response.text

    async def test_get_me_sin_auth_401(self, client: AsyncClient):
        response = await client.get("/api/reports/me")
        assert response.status_code == 401

    async def test_get_me_solo_propios(self, client: AsyncClient, db_session):
        u1 = await _crear_usuario(
            db_session, "u1@x.com", "u1", es_admin=False, activo=True
        )
        u2 = await _crear_usuario(
            db_session, "u2@x.com", "u2", es_admin=False, activo=True
        )
        await db_session.commit()

        # u1 crea dos reportes, u2 crea uno
        await client.post(
            "/api/reports",
            json={"tipo": "fallo", "descripcion": "Reporte u1 a"},
            headers={"Authorization": f"Bearer {_token(u1.id_usuario)}"},
        )
        await client.post(
            "/api/reports",
            json={"tipo": "error", "descripcion": "Reporte u1 b"},
            headers={"Authorization": f"Bearer {_token(u1.id_usuario)}"},
        )
        await client.post(
            "/api/reports",
            json={"tipo": "fallo", "descripcion": "Reporte u2"},
            headers={"Authorization": f"Bearer {_token(u2.id_usuario)}"},
        )

        response = await client.get(
            "/api/reports/me",
            headers={"Authorization": f"Bearer {_token(u1.id_usuario)}"},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert len(data) == 2
        for item in data:
            # ReporteMeDTO no expone id_usuario, nota_admin ni resuelto_por
            assert "id_usuario" not in item
            assert "nota_admin" not in item
            assert "resuelto_por" not in item
            assert item["descripcion"] in ("Reporte u1 a", "Reporte u1 b")

    async def test_get_me_no_expone_campos_admin(self, client: AsyncClient, db_session):
        usuario = await _crear_usuario(
            db_session, "campos@x.com", "campos", es_admin=False, activo=True
        )
        await db_session.commit()
        await client.post(
            "/api/reports",
            json={"tipo": "fallo", "descripcion": "Solo propios"},
            headers={"Authorization": f"Bearer {_token(usuario.id_usuario)}"},
        )
        response = await client.get(
            "/api/reports/me",
            headers={"Authorization": f"Bearer {_token(usuario.id_usuario)}"},
        )
        assert response.status_code == 200
        item = response.json()[0]
        assert "nota_admin" not in item
        assert "resuelto_por" not in item
        assert "id_reporte" in item
        assert "estado" in item
        assert "creado_at" in item


@pytest.mark.asyncio
class TestReportesAdmin:
    """Flujo de admin: listar, moderar y que el usuario vea el cambio."""

    async def _crear_reporte_en_bd(self, session, id_usuario, tipo="fallo", estado="pendiente"):
        from app.models.content import ReporteModeracion

        reporte = ReporteModeracion(
            id_usuario=id_usuario,
            tipo=tipo,
            descripcion="Descripcion de prueba",
            estado=estado,
            creado_at=datetime.now(UTC),
        )
        session.add(reporte)
        await session.flush()
        await session.refresh(reporte)
        return reporte

    async def test_admin_ve_reporte_y_conteo(self, client: AsyncClient, db_session):
        admin = await _crear_usuario(
            db_session, "admin@x.com", "admin", es_admin=True, activo=True
        )
        usuario = await _crear_usuario(
            db_session, "user@x.com", "user", es_admin=False, activo=True
        )
        await db_session.commit()

        await self._crear_reporte_en_bd(db_session, usuario.id_usuario, tipo="fallo")
        await self._crear_reporte_en_bd(db_session, usuario.id_usuario, tipo="sugerencia")
        await db_session.commit()

        response = await client.get(
            "/api/admin/reports",
            headers={"Authorization": f"Bearer {_token(admin.id_usuario)}"},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["total"] >= 2
        assert "conteo_por_estado" in data
        assert data["conteo_por_estado"].get("pendiente", 0) >= 2
        # Los reportes creados por usuario aparecen inmediatamente en el listado
        assert len(data["reportes"]) >= 2

    async def test_admin_actualiza_estado_valido(self, client: AsyncClient, db_session):
        admin = await _crear_usuario(
            db_session, "admin2@x.com", "admin2", es_admin=True, activo=True
        )
        usuario = await _crear_usuario(
            db_session, "user2@x.com", "user2", es_admin=False, activo=True
        )
        await db_session.commit()
        reporte = await self._crear_reporte_en_bd(
            db_session, usuario.id_usuario, tipo="fallo", estado="pendiente"
        )

        # Admin pasa a resuelto con nota
        response = await client.patch(
            f"/api/admin/reports/{reporte.id_reporte}",
            json={"estado": "resuelto", "nota_admin": "Ya esta arreglado"},
            headers={"Authorization": f"Bearer {_token(admin.id_usuario)}"},
        )
        assert response.status_code == 200, response.text

        # El usuario ve el nuevo estado en GET /api/reports/me
        response_me = await client.get(
            "/api/reports/me",
            headers={"Authorization": f"Bearer {_token(usuario.id_usuario)}"},
        )
        assert response_me.status_code == 200
        items = response_me.json()
        actualizado = next(i for i in items if i["id_reporte"] == reporte.id_reporte)
        assert actualizado["estado"] == "resuelto"

    async def test_admin_estado_invalido_400(self, client: AsyncClient, db_session):
        admin = await _crear_usuario(
            db_session, "admin3@x.com", "admin3", es_admin=True, activo=True
        )
        usuario = await _crear_usuario(
            db_session, "user3@x.com", "user3", es_admin=False, activo=True
        )
        await db_session.commit()
        reporte = await self._crear_reporte_en_bd(
            db_session, usuario.id_usuario, tipo="fallo", estado="pendiente"
        )

        response = await client.patch(
            f"/api/admin/reports/{reporte.id_reporte}",
            json={"estado": "estado_inexistente", "nota_admin": "x"},
            headers={"Authorization": f"Bearer {_token(admin.id_usuario)}"},
        )
        assert response.status_code == 400, response.text

    async def test_admin_reabrir_limpia_resuelto(self, client: AsyncClient, db_session):
        admin = await _crear_usuario(
            db_session, "admin4@x.com", "admin4", es_admin=True, activo=True
        )
        usuario = await _crear_usuario(
            db_session, "user4@x.com", "user4", es_admin=False, activo=True
        )
        await db_session.commit()
        reporte = await self._crear_reporte_en_bd(
            db_session, usuario.id_usuario, tipo="fallo", estado="resuelto"
        )
        # Forzar resuelto_at y resuelto_por en BD
        from app.models.content import ReporteModeracion
        from sqlalchemy import update

        await db_session.execute(
            update(ReporteModeracion)
            .where(ReporteModeracion.id_reporte == reporte.id_reporte)
            .values(resuelto_at=datetime.now(UTC), resuelto_por=admin.id_usuario)
        )
        await db_session.commit()

        # Reabrir a pendiente -> se limpian resuelto_at y resuelto_por
        response = await client.patch(
            f"/api/admin/reports/{reporte.id_reporte}",
            json={"estado": "pendiente", "nota_admin": None},
            headers={"Authorization": f"Bearer {_token(admin.id_usuario)}"},
        )
        assert response.status_code == 200, response.text

        # Verificar en BD que se limpiaron
        from sqlalchemy import select
        result = await db_session.execute(
            select(ReporteModeracion).where(ReporteModeracion.id_reporte == reporte.id_reporte)
        )
        reporte_db = result.scalar_one()
        assert reporte_db.resuelto_at is None
        assert reporte_db.resuelto_por is None

    async def test_admin_reporte_no_existente_404(self, client: AsyncClient, db_session):
        admin = await _crear_usuario(
            db_session, "admin5@x.com", "admin5", es_admin=True, activo=True
        )
        await db_session.commit()
        response = await client.patch(
            "/api/admin/reports/999999",
            json={"estado": "resuelto", "nota_admin": "x"},
            headers={"Authorization": f"Bearer {_token(admin.id_usuario)}"},
        )
        assert response.status_code == 404
