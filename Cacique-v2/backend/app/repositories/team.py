from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.team import Equipo
from app.repositories.base import BaseRepository


class EquipoRepository(BaseRepository[Equipo]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Equipo)

    async def upsert_by_espn_id(self, data: dict) -> Equipo:
        """Upsert por espn_id (único).

        `escudo_url` solo se sobrescribe si el nuevo valor no es None ni vacío, para
        no borrar escudos ya guardados cuando ESPN devuelva una respuesta sin logo.
        """
        stmt = insert(Equipo).values(**data)
        set_values = {
            "nombre": stmt.excluded.nombre,
            "pais": stmt.excluded.pais,
            "estadio": stmt.excluded.estadio,
            "director_tecnico": stmt.excluded.director_tecnico,
        }
        # Solo actualizar escudo_url si el nuevo valor no es None ni vacío
        escudo_url = data.get("escudo_url")
        if escudo_url:
            set_values["escudo_url"] = stmt.excluded.escudo_url
        stmt = stmt.on_conflict_do_update(
            index_elements=["espn_id"],
            set_=set_values,
        ).returning(Equipo)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def get_by_espn_id(self, espn_id: str) -> Equipo | None:
        stmt = select(Equipo).where(Equipo.espn_id == espn_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_ids(self, ids_equipo: list[int]) -> list[Equipo]:
        """Obtiene los equipos indicados por id (sin orden garantizado)."""
        if not ids_equipo:
            return []
        stmt = select(Equipo).where(Equipo.id_equipo.in_(ids_equipo))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_map_espn_id_to_id(self, espn_ids: list[str]) -> dict[str, int]:
        """Obtiene mapeo espn_id -> id_equipo para lista de IDs."""
        if not espn_ids:
            return {}
        stmt = select(Equipo.espn_id, Equipo.id_equipo).where(Equipo.espn_id.in_(espn_ids))
        result = await self.session.execute(stmt)
        return {row.espn_id: row.id_equipo for row in result.all()}

    async def search_by_name(self, query: str, limit: int = 20) -> list[Equipo]:
        stmt = select(Equipo).where(Equipo.nombre.ilike(f"%{query}%")).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())