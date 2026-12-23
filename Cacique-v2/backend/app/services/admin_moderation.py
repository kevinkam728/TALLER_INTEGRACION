"""Servicio de moderacion de reportes de usuarios."""

from datetime import UTC, datetime

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import NotFoundError, ValidationError
from app.models.content import ReporteModeracion

# --- Constantes compartidas de tipo y estado (reutilizadas por API y servicio) ---
# Tipos de reporte: reporte/error y mejora/sugerencia (y variantes afines).
REPORTE_TIPOS_PERMITIDOS: frozenset[str] = frozenset(
    {"fallo", "error", "mejora", "sugerencia", "contenido", "otro"}
)
# Estados del ciclo de vida de un reporte.
REPORTE_ESTADOS_PERMITIDOS: frozenset[str] = frozenset(
    {"pendiente", "en_revision", "resuelto", "rechazado"}
)
# Estados considerados "cerrados" (establecen resuelto_at / resuelto_por).
REPORTE_ESTADOS_CERRADOS: frozenset[str] = frozenset({"resuelto", "rechazado"})

ESTADO_INICIAL_REPORTE = "pendiente"


class AdminModerationService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def crear_reporte(
        self,
        id_usuario: int,
        tipo: str,
        referencia: str | None,
        descripcion: str,
    ) -> ReporteModeracion:
        """Crea un reporte de moderacion (cualquier usuario autenticado).

        El estado inicial lo impone el servidor (nunca llega del cliente).
        """
        reporte = ReporteModeracion(
            id_usuario=id_usuario,
            tipo=tipo,
            referencia=referencia,
            descripcion=descripcion,
            estado=ESTADO_INICIAL_REPORTE,
            creado_at=datetime.now(UTC),
        )
        self.session.add(reporte)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(reporte)
        return reporte

    async def listar_reportes(
        self,
        estado: str | None = None,
        tipo: str | None = None,
        id_usuario: int | None = None,
        limit: int = 50,
        offset: int = 0,
        cargar_usuario: bool = False,
    ) -> tuple[list[ReporteModeracion], int, dict[str, int]]:
        """Lista reportes con filtros, paginacion y conteo por estado.

        Si `cargar_usuario` es True, se precarga la relacion `usuario` para
        poder exponer el nombre del reportante sin consultas N+1.
        """
        stmt = select(ReporteModeracion)
        if cargar_usuario:
            stmt = stmt.options(selectinload(ReporteModeracion.usuario))
        conditions = []

        if estado:
            conditions.append(ReporteModeracion.estado == estado)
        if tipo:
            conditions.append(ReporteModeracion.tipo == tipo)
        if id_usuario is not None:
            conditions.append(ReporteModeracion.id_usuario == id_usuario)

        if conditions:
            stmt = stmt.where(and_(*conditions))

        # Conteo por estado (sin filtros de estado/tipo para el desglose)
        conteo_stmt = select(
            ReporteModeracion.estado, func.count(ReporteModeracion.id_reporte)
        ).group_by(ReporteModeracion.estado)
        conteo_result = await self.session.execute(conteo_stmt)
        conteo_por_estado = {row[0]: row[1] for row in conteo_result.all()}

        count_stmt = select(func.count(ReporteModeracion.id_reporte))
        if conditions:
            count_stmt = count_stmt.where(and_(*conditions))

        stmt = stmt.order_by(ReporteModeracion.creado_at.desc()).limit(limit).offset(offset)

        result = await self.session.execute(stmt)
        reportes = list(result.scalars().all())

        total_result = await self.session.execute(count_stmt)
        total = total_result.scalar_one()

        return reportes, total, conteo_por_estado

    async def obtener_reporte(self, id_reporte: int) -> ReporteModeracion | None:
        """Obtiene un reporte por ID."""
        return await self.session.get(ReporteModeracion, id_reporte)

    async def actualizar_estado(
        self,
        id_reporte: int,
        estado: str,
        nota_admin: str | None,
        id_admin: int,
    ) -> ReporteModeracion | None:
        """Actualiza el estado y nota de un reporte (solo admin).

        Valida que `estado` pertenezca a los estados permitidos.
        Al pasar a un estado cerrado se completa `resuelto_at` y `resuelto_por`;
        al reabrirse (estado no cerrado) se limpian ambos.
        """
        if estado not in REPORTE_ESTADOS_PERMITIDOS:
            permitidos = ", ".join(sorted(REPORTE_ESTADOS_PERMITIDOS))
            raise ValidationError(
                f"Estado no valido: {estado}. Valores permitidos: {permitidos}"
            )

        reporte = await self.session.get(ReporteModeracion, id_reporte)
        if not reporte:
            raise NotFoundError("Reporte", id_reporte)

        reporte.estado = estado
        reporte.nota_admin = nota_admin
        reporte.resuelto_por = id_admin
        if estado in REPORTE_ESTADOS_CERRADOS:
            reporte.resuelto_at = datetime.now(UTC)
        else:
            reporte.resuelto_at = None
            reporte.resuelto_por = None

        await self.session.commit()
        await self.session.refresh(reporte)
        return reporte
