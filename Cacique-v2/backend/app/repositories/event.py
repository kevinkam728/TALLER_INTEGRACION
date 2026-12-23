from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Evento
from app.repositories.base import BaseRepository


class EventoRepository(BaseRepository[Evento]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Evento)

    async def upsert_by_event_key(self, data: dict) -> Evento:
        """Upsert por (id_partido, espn_event_key) único."""
        stmt = insert(Evento).values(**data)
        stmt = stmt.on_conflict_do_update(
            index_elements=["id_partido", "espn_event_key"],
            set_={
                "nro_evento": stmt.excluded.nro_evento,
                "tipo": stmt.excluded.tipo,
                "descripcion": stmt.excluded.descripcion,
                "minuto": stmt.excluded.minuto,
                "origen": stmt.excluded.origen,
            },
        ).returning(Evento)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def get_next_nro_evento(self, id_partido: int) -> int:
        """Obtiene el siguiente nro_evento disponible para un partido."""
        stmt = select(func.coalesce(func.max(Evento.nro_evento), 0)).where(Evento.id_partido == id_partido)
        result = await self.session.execute(stmt)
        return result.scalar_one() + 1

    async def get_by_partido(self, id_partido: int) -> list[Evento]:
        stmt = select(Evento).where(Evento.id_partido == id_partido).order_by(Evento.nro_evento)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_by_partido(self, id_partido: int) -> int:
        stmt = select(func.count(Evento.nro_evento)).where(Evento.id_partido == id_partido)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def exists_by_key(self, id_partido: int, espn_event_key: str) -> bool:
        stmt = select(Evento).where(
            Evento.id_partido == id_partido,
            Evento.espn_event_key == espn_event_key,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None