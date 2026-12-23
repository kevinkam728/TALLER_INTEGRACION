"""Rutas del panel de administrador (/api/admin/*).

Todas las rutas requieren rol de administrador (require_admin).
GET = read-only absoluto; escritura solo via servicios invocados por POST/PATCH/DELETE.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_admin
from app.api.routes.simulator import simulator
from app.core.database import async_session_maker, get_async_session
from app.core.exceptions import ExternalAPIError, NotFoundError, ValidationError
from app.models.user import Usuario
from app.schemas.admin import (
    BackupCreateResponse,
    BackupFileInfo,
    BackupListResponse,
    KPIResponse,
    ReporteListResponse,
    ReporteModeracionDTO,
    ReporteUpdateDTO,
    SimuladorListResponse,
    SyncPendingResponse,
    SystemStatusResponse,
    UsuarioAdminDTO,
    UsuarioListResponse,
    UsuarioMessage,
    UsuarioUpdateDTO,
)
from app.services.admin_backups import AdminBackupsService
from app.services.admin_moderation import AdminModerationService
from app.services.admin_system import AdminSystemService
from app.services.admin_users import AdminUsersService
from app.services.sync_service import SyncService

router = APIRouter(prefix="/api/admin", tags=["admin"])

backups_service = AdminBackupsService()

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Usuarios
# ---------------------------------------------------------------------------


@router.get("/users", response_model=UsuarioListResponse, status_code=status.HTTP_200_OK)
async def list_users(
    current_user: Annotated[Usuario, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
    q: str | None = Query(None, description="Busqueda por nombre de usuario o correo"),
    rol: str | None = Query(None, description="Filtrar por rol: admin|user"),
    activo: bool | None = Query(None, description="Filtrar por estado activo"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Listado de usuarios con busqueda, filtro por rol/estado y paginacion. Read-only."""
    service = AdminUsersService(session)
    usuarios, total = await service.list_users(
        q=q, rol=rol, activo=activo, limit=limit, offset=offset
    )
    items = []
    for u in usuarios:
        items.append(
            UsuarioAdminDTO(
                id_usuario=u.id_usuario,
                correo=u.correo,
                nombre_usuario=u.nombre_usuario,
                es_admin=u.es_admin,
                activo=u.activo,
                fecha_registro=u.fecha_registro,
                telegram_vinculado=bool(u.chat_id_telegram),
            )
        )
    return UsuarioListResponse(usuarios=items, total=total, limit=limit, offset=offset)


@router.patch("/users/{user_id}", response_model=UsuarioMessage, status_code=status.HTTP_200_OK)
async def update_user(
    user_id: int,
    data: UsuarioUpdateDTO,
    current_user: Annotated[Usuario, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Cambia rol o bloquea/desbloquea un usuario. Guardrails: no auto-bloqueo, no auto-quitar admin,
    no dejar al sistema sin al menos un admin activo."""
    if user_id == current_user.id_usuario:
        if data.es_admin is not None and not data.es_admin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No puedes quitarte tu propio rol de administrador",
            )
        if data.activo is not None and not data.activo:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No puedes desactivar tu propia cuenta",
            )

    service = AdminUsersService(session)

    usuario = await service.get_user(user_id)
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    # Calcular nuevo estado de admin y activo para validar ultimo admin
    nuevo_es_admin = data.es_admin if data.es_admin is not None else usuario.es_admin
    nuevo_activo = data.activo if data.activo is not None else usuario.activo

    # Solo evaluar el guardrail del ultimo admin activo si es necesario
    admin_activos = await service.count_admins_activos()

    if (
        usuario.es_admin
        and usuario.activo
        and not nuevo_es_admin
        and admin_activos <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede quitar el rol de administrador: quedaria el sistema sin al menos un admin activo",
        )

    if usuario.es_admin and usuario.activo and not nuevo_activo and admin_activos <= 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede desactivar el unico administrador activo",
        )

    updated = await service.update_user(user_id, data.es_admin, data.activo)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    return UsuarioMessage(mensaje="Usuario actualizado correctamente", user_id=updated.id_usuario)


@router.delete("/users/{user_id}", response_model=UsuarioMessage, status_code=status.HTTP_200_OK)
async def delete_user(
    user_id: int,
    current_user: Annotated[Usuario, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Elimina una cuenta de usuario. Guardrails: no auto-eliminacion, no dejar sin admin activo."""
    if user_id == current_user.id_usuario:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puedes eliminar tu propia cuenta",
        )

    service = AdminUsersService(session)
    usuario = await service.get_user(user_id)
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    if usuario.es_admin and usuario.activo:
        admin_activos = await service.count_admins_activos()
        if admin_activos <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="No se puede eliminar el unico administrador activo",
            )

    ok = await service.delete_user(user_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    return UsuarioMessage(mensaje="Cuenta eliminada correctamente", user_id=user_id)


# ---------------------------------------------------------------------------
# Resumen y estado del sistema
# ---------------------------------------------------------------------------


@router.get("/summary", response_model=KPIResponse, status_code=status.HTTP_200_OK)
async def summary(
    current_user: Annotated[Usuario, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """KPIs reales de base de datos y disco. Read-only."""
    service = AdminSystemService(session)
    data = await service.kpis()
    return KPIResponse(**data)


@router.get("/system/status", response_model=SystemStatusResponse, status_code=status.HTTP_200_OK)
async def system_status(
    current_user: Annotated[Usuario, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Estado real de subsistemas y metricas operativas. Read-only."""
    service = AdminSystemService(session)
    data = await service.system_status()
    return SystemStatusResponse(**data)


# ---------------------------------------------------------------------------
# Backups
# ---------------------------------------------------------------------------


@router.get("/backups", response_model=BackupListResponse, status_code=status.HTTP_200_OK)
async def list_backups(
    current_user: Annotated[Usuario, Depends(require_admin)],
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """Lista archivos de respaldo reales en disco (ordenados por fecha desc). Read-only."""
    archivos = backups_service.listar()
    total = len(archivos)
    items = archivos[offset : offset + limit]
    return BackupListResponse(
        backups=[
            BackupFileInfo(nombre=a["nombre"], fecha=a["fecha"], tamano_bytes=a["tamano_bytes"])
            for a in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/backups", response_model=BackupCreateResponse, status_code=status.HTTP_201_CREATED)
async def crear_backup(
    current_user: Annotated[Usuario, Depends(require_admin)],
):
    """Ejecuta un respaldo real con pg_dump. Nunca simula."""
    try:
        resultado = await backups_service.crear_respaldo()
    except ExternalAPIError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        ) from None
    return BackupCreateResponse(**resultado)


@router.get("/backups/{filename}/download", status_code=status.HTTP_200_OK)
async def download_backup(
    filename: str,
    current_user: Annotated[Usuario, Depends(require_admin)],
):
    """Descarga segura de un archivo de respaldo. Validacion anti path-traversal."""
    try:
        ruta = backups_service.descarga_path(filename)
    except ExternalAPIError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from None

    if not ruta.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Backup no encontrado")

    return FileResponse(path=ruta, filename=ruta.name, media_type="application/octet-stream")


@router.delete("/backups/{filename}", response_model=UsuarioMessage, status_code=status.HTTP_200_OK)
async def delete_backup(
    filename: str,
    current_user: Annotated[Usuario, Depends(require_admin)],
):
    """Borra un archivo de respaldo. Validacion anti path-traversal."""
    try:
        ruta = backups_service.borrar_path(filename)
    except ExternalAPIError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from None

    if not ruta.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Backup no encontrado")

    ruta.unlink()
    return UsuarioMessage(mensaje="Backup eliminado correctamente", user_id=None)


# ---------------------------------------------------------------------------
# Moderacion
# ---------------------------------------------------------------------------


@router.get("/reports", response_model=ReporteListResponse, status_code=status.HTTP_200_OK)
async def list_reports(
    current_user: Annotated[Usuario, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
    estado: str | None = Query(None, description="Filtrar por estado"),
    tipo: str | None = Query(None, description="Filtrar por tipo"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Listado de reportes de moderacion con filtro, paginacion y conteo por estado. Read-only."""
    service = AdminModerationService(session)
    reportes, total, conteo_por_estado = await service.listar_reportes(
        estado=estado,
        tipo=tipo,
        limit=limit,
        offset=offset,
        cargar_usuario=True,
    )
    items = []
    for r in reportes:
        dto = ReporteModeracionDTO.model_validate(r)
        dto.nombre_usuario = r.usuario.nombre_usuario if r.usuario else None
        items.append(dto)
    return ReporteListResponse(
        reportes=items,
        total=total,
        conteo_por_estado=conteo_por_estado,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/reports/{id_reporte}", response_model=UsuarioMessage, status_code=status.HTTP_200_OK
)
async def actualizar_reporte(
    id_reporte: int,
    data: ReporteUpdateDTO,
    current_user: Annotated[Usuario, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Cambia el estado de un reporte y guarda nota_admin (solo admin)."""
    service = AdminModerationService(session)
    try:
        await service.actualizar_estado(
            id_reporte=id_reporte,
            estado=data.estado,
            nota_admin=data.nota_admin,
            id_admin=current_user.id_usuario,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    return UsuarioMessage(mensaje="Reporte actualizado correctamente", user_id=id_reporte)


# ---------------------------------------------------------------------------
# Simulador (reutilizando GestorSimulador existente)
# ---------------------------------------------------------------------------


@router.get("/simulator", response_model=SimuladorListResponse, status_code=status.HTTP_200_OK)
async def list_simulador(
    current_user: Annotated[Usuario, Depends(require_admin)],
):
    """Lista simulaciones activas. Read-only."""
    simulaciones = await simulator.list_active_simulations()
    return SimuladorListResponse(simulaciones=simulaciones, total=len(simulaciones))


# ---------------------------------------------------------------------------
# Acciones de sistema (POST, nunca GET)
# ---------------------------------------------------------------------------


@router.post(
    "/system/sync-pending-enrichments",
    response_model=SyncPendingResponse,
    status_code=status.HTTP_200_OK,
)
async def sync_pending_enrichments(
    current_user: Annotated[Usuario, Depends(require_admin)],
):
    """Dispara un lote controlado de enriquecimiento pendiente. Nunca desde GET."""
    service = SyncService(async_session_maker)
    try:
        resultado = await service.sync_pending_enrichments()
    except Exception as e:  # noqa: BLE001
        logger.exception("Error en sync_pending_enrichments")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error en enriquecimiento pendiente: {type(e).__name__}",
        ) from None
    return SyncPendingResponse(
        mensaje="Enriquecimiento pendiente ejecutado",
        partido_procesados=resultado.get("enriquecidos", 0),
        candidatos=resultado.get("candidatos", 0),
        enriquecidos=resultado.get("enriquecidos", 0),
        errores=resultado.get("errores", []),
    )


@router.post(
    "/system/sync-daily", response_model=SyncPendingResponse, status_code=status.HTTP_200_OK
)
async def sync_daily(
    current_user: Annotated[Usuario, Depends(require_admin)],
):
    """Sincroniza partidos del dia de hoy. Nunca desde GET."""
    service = SyncService(async_session_maker)
    try:
        resultado = await service.sync_today_matches()
    except Exception as e:  # noqa: BLE001
        logger.exception("Error en sync_daily")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error en sincronizacion diaria: {type(e).__name__}",
        ) from None
    return SyncPendingResponse(
        mensaje="Sincronizacion diaria ejecutada",
        partido_procesados=resultado.get("partidos_procesados", 0),
        candidatos=resultado.get("partidos_procesados", 0),
        enriquecidos=resultado.get("partidos_enriquecidos", 0),
        errores=resultado.get("errores", []),
    )
