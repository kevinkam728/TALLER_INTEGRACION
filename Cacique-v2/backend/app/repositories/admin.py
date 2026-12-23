from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import Auditoria, Backup
from app.repositories.base import BaseRepository


class BackupRepository(BaseRepository[Backup]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Backup)

    async def get_latest(self, limit: int = 10) -> list[Backup]:
        stmt = select(Backup).order_by(Backup.fecha.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


class AuditoriaRepository(BaseRepository[Auditoria]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Auditoria)

    async def log(
        self,
        servicio: str,
        operacion: str,
        estado: str,
        latencia_ms: int | None = None,
        detalle: str | None = None,
    ) -> Auditoria:
        obj = Auditoria(
            servicio=servicio,
            operacion=operacion,
            estado=estado,
            latencia_ms=latencia_ms,
            detalle=detalle,
        )
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def get_by_servicio(self, servicio: str, limit: int = 100) -> list[Auditoria]:
        stmt = select(Auditoria).where(Auditoria.servicio == servicio).order_by(Auditoria.fecha.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())