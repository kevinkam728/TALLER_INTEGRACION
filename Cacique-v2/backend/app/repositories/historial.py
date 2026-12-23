from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.historial import Historial
from app.repositories.base import BaseRepository


class HistorialRepository(BaseRepository[Historial]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Historial)

    async def upsert(self, id_partido: int, timestamp: datetime, prob_local: float, prob_visitante: float, prob_empate: float) -> Historial:
        stmt = insert(Historial).values(
            id_partido=id_partido,
            timestamp=timestamp,
            prob_local=prob_local,
            prob_visitante=prob_visitante,
            prob_empate=prob_empate,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["id_partido", "timestamp"],
            set_={
                "prob_local": stmt.excluded.prob_local,
                "prob_visitante": stmt.excluded.prob_visitante,
                "prob_empate": stmt.excluded.prob_empate,
            },
        ).returning(Historial)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def get_latest(self, id_partido: int) -> Historial | None:
        stmt = select(Historial).where(Historial.id_partido == id_partido).order_by(Historial.timestamp.desc()).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all_by_partido(self, id_partido: int) -> list[Historial]:
        stmt = select(Historial).where(Historial.id_partido == id_partido).order_by(Historial.timestamp)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())