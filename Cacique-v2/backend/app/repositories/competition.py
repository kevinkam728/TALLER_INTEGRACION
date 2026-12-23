from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.competition import Competicion, Copa, Liga
from app.repositories.base import BaseRepository


class CompeticionRepository(BaseRepository[Competicion]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Competicion)

    async def upsert_by_espn_slug(self, data: dict) -> Competicion:
        """Upsert por espn_slug (único).

        `logo_url` solo se sobrescribe si el nuevo valor no es None ni vacío, para
        no borrar escudos ya guardados cuando ESPN devuelva una respuesta sin logo.
        """
        stmt = insert(Competicion).values(**data)
        set_values = {
            "nombre": stmt.excluded.nombre,
            "temporada": stmt.excluded.temporada,
            "pais": stmt.excluded.pais,
        }
        # Solo actualizar logo_url si el nuevo valor no es None ni vacío
        logo_url = data.get("logo_url")
        if logo_url:
            set_values["logo_url"] = stmt.excluded.logo_url
        stmt = stmt.on_conflict_do_update(
            index_elements=["espn_slug"],
            set_=set_values,
        ).returning(Competicion)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def get_by_espn_slug(self, espn_slug: str) -> Competicion | None:
        stmt = select(Competicion).where(Competicion.espn_slug == espn_slug)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all_with_specialization(self) -> list[Competicion]:
        stmt = select(Competicion)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


class LigaRepository(BaseRepository[Liga]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Liga)

    async def upsert(self, id_competicion: int, cantidad_fechas: int | None, formato_texto: str | None) -> Liga:
        stmt = insert(Liga).values(
            id_competicion=id_competicion,
            cantidad_fechas=cantidad_fechas,
            formato_texto=formato_texto,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["id_competicion"],
            set_={
                "cantidad_fechas": stmt.excluded.cantidad_fechas,
                "formato_texto": stmt.excluded.formato_texto,
            },
        ).returning(Liga)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()


class CopaRepository(BaseRepository[Copa]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Copa)

    async def upsert(self, id_competicion: int, existen_vueltas: bool) -> Copa:
        stmt = insert(Copa).values(
            id_competicion=id_competicion,
            existen_vueltas=existen_vueltas,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["id_competicion"],
            set_={"existen_vueltas": stmt.excluded.existen_vueltas},
        ).returning(Copa)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()