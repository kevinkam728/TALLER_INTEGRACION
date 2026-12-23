from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_active_user, get_current_admin_user
from app.core.database import get_async_session
from app.models.user import Usuario
from app.schemas.admin import ReporteCreateDTO, ReporteMeDTO, ReporteModeracionDTO
from app.schemas.reports import (
    AuditLogsResponse,
    EloRankingReport,
    OverviewReport,
    ProbabilityAccuracyReport,
)
from app.services.admin_moderation import (
    AdminModerationService,
    REPORTE_TIPOS_PERMITIDOS,
)
from app.services.report_service import ReportService

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/overview", response_model=OverviewReport)
async def get_overview(
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Metricas globales de la plataforma (read-only)."""
    report_service = ReportService(session)
    return await report_service.get_overview()


@router.get("/elo-ranking", response_model=EloRankingReport)
async def get_elo_ranking(
    session: Annotated[AsyncSession, Depends(get_async_session)],
    limit: int = Query(50, ge=1, le=200),
):
    """Ranking de equipos por Elo calculado (read-only)."""
    report_service = ReportService(session)
    return await report_service.get_elo_ranking(limit)


@router.get("/probability-accuracy", response_model=ProbabilityAccuracyReport)
async def get_probability_accuracy(
    session: Annotated[AsyncSession, Depends(get_async_session)],
    limit: int = Query(100, ge=1, le=500),
):
    """Precision de probabilidades: Brier score y tasa de acierto (read-only)."""
    report_service = ReportService(session)
    return await report_service.get_probability_accuracy(limit)


@router.get("/admin/audit-logs", response_model=AuditLogsResponse)
async def get_audit_logs(
    current_user: Annotated["Usuario", Depends(get_current_admin_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    servicio: str | None = Query(None),
    estado: str | None = Query(None),
):
    """Logs de auditoria (solo admin)."""
    report_service = ReportService(session)
    return await report_service.get_audit_logs(limit, offset, servicio, estado)


@router.post(
    "",
    response_model=ReporteModeracionDTO,
    status_code=status.HTTP_201_CREATED,
)
async def crear_reporte(
    data: ReporteCreateDTO,
    current_user: Annotated[Usuario, Depends(get_current_active_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Crea un reporte de moderacion (cualquier usuario autenticado y activo).

    - id_usuario se toma exclusivamente del token autenticado (nunca del body).
    - el estado inicial lo impone el servidor.
    - tipo debe pertenecer a los tipos permitidos.
    - descripcion no puede quedar vacia despues de strip.
    """
    if data.tipo not in REPORTE_TIPOS_PERMITIDOS:
        permitidos = ", ".join(sorted(REPORTE_TIPOS_PERMITIDOS))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tipo de reporte no valido. Valores permitidos: {permitidos}",
        )

    descripcion = (data.descripcion or "").strip()
    if not descripcion:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La descripcion no puede estar vacia",
        )

    service = AdminModerationService(session)
    reporte = await service.crear_reporte(
        id_usuario=current_user.id_usuario,
        tipo=data.tipo,
        referencia=data.referencia,
        descripcion=descripcion,
    )
    return ReporteModeracionDTO.model_validate(reporte)


@router.get(
    "/me",
    response_model=list[ReporteMeDTO],
    status_code=status.HTTP_200_OK,
)
async def listar_mis_reportes(
    current_user: Annotated[Usuario, Depends(get_current_active_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Listado de los reportes propios del usuario autenticado (read-only, paginado).

    No expone nota_admin ni resuelto_por (campos exclusivos de admin).
    """
    service = AdminModerationService(session)
    reportes, _total, _conteo = await service.listar_reportes(
        id_usuario=current_user.id_usuario,
        limit=limit,
        offset=offset,
    )
    return [ReporteMeDTO.model_validate(r) for r in reportes]
