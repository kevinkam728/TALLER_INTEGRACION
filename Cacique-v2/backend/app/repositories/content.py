from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content import Noticia, NoticiaEquipoSobre, Reporte
from app.repositories.base import BaseRepository


class ReporteRepository(BaseRepository[Reporte]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Reporte)

    async def get_by_usuario(self, id_usuario: int) -> list[Reporte]:
        stmt = select(Reporte).where(Reporte.id_usuario == id_usuario).order_by(Reporte.fecha.desc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


class NoticiaRepository(BaseRepository[Noticia]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Noticia)

    async def upsert_by_external_url(self, data: dict) -> Noticia:
        """Upsert por external_url (único, nullable)."""
        external_url = data.get("external_url")
        if external_url:
            stmt = insert(Noticia).values(**data)
            stmt = stmt.on_conflict_do_update(
                index_elements=["external_url"],
                set_={
                    "titulo": stmt.excluded.titulo,
                    "contenido": stmt.excluded.contenido,
                    "fecha": stmt.excluded.fecha,
                },
            ).returning(Noticia)
            result = await self.session.execute(stmt)
            await self.session.flush()
            return result.scalar_one()
        obj = Noticia(**data)
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def get_latest(self, limit: int = 20) -> list[Noticia]:
        stmt = select(Noticia).order_by(Noticia.fecha.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def search(self, query: str, limit: int = 20) -> list[Noticia]:
        stmt = select(Noticia).where(
            Noticia.titulo.ilike(f"%{query}%") | Noticia.contenido.ilike(f"%{query}%")
        ).order_by(Noticia.fecha.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


class NoticiaEquipoSobreRepository(BaseRepository[NoticiaEquipoSobre]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, NoticiaEquipoSobre)

    async def link(self, id_noticia: int, id_equipo: int) -> NoticiaEquipoSobre:
        stmt = insert(NoticiaEquipoSobre).values(id_noticia=id_noticia, id_equipo=id_equipo)
        stmt = stmt.on_conflict_do_nothing(index_elements=["id_noticia", "id_equipo"]).returning(NoticiaEquipoSobre)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()