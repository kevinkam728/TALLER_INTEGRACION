from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.player import Jugador
from app.repositories.base import BaseRepository


class JugadorRepository(BaseRepository[Jugador]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Jugador)

    async def upsert_by_espn_id(self, data: dict) -> Jugador:
        """Upsert por espn_id (único, puede ser NULL)."""
        # Si no hay espn_id, usamos nombre + id_equipo como clave compuesta lógica
        espn_id = data.get("espn_id")
        if espn_id:
            stmt = insert(Jugador).values(**data)
            stmt = stmt.on_conflict_do_update(
                index_elements=["espn_id"],
                set_={
                    "id_equipo": stmt.excluded.id_equipo,
                    "nombre": stmt.excluded.nombre,
                    "posicion": stmt.excluded.posicion,
                    "nacionalidad": stmt.excluded.nacionalidad,
                    "estadisticas_temporada": stmt.excluded.estadisticas_temporada,
                },
            ).returning(Jugador)
        else:
            # Sin espn_id, insert simple (puede duplicar si mismo nombre/equipo)
            obj = Jugador(**data)
            self.session.add(obj)
            await self.session.flush()
            return obj

        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def get_by_espn_id(self, espn_id: str) -> Jugador | None:
        stmt = select(Jugador).where(Jugador.espn_id == espn_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_equipo(self, id_equipo: int) -> list[Jugador]:
        stmt = select(Jugador).where(Jugador.id_equipo == id_equipo)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())