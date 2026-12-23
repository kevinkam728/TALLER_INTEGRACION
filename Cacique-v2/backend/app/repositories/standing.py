from sqlalchemy import and_, desc, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.standing import Posicion
from app.repositories.base import BaseRepository


class PosicionRepository(BaseRepository[Posicion]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Posicion)

    async def upsert(self, data: dict) -> Posicion:
        """Upsert por (id_competicion, temporada, grupo, id_equipo) único."""
        stmt = insert(Posicion).values(**data)
        stmt = stmt.on_conflict_do_update(
            index_elements=["id_competicion", "temporada", "grupo", "id_equipo"],
            set_={
                "posicion": stmt.excluded.posicion,
                "puntos": stmt.excluded.puntos,
                "jugados": stmt.excluded.jugados,
                "ganados": stmt.excluded.ganados,
                "empatados": stmt.excluded.empatados,
                "perdidos": stmt.excluded.perdidos,
                "goles_favor": stmt.excluded.goles_favor,
                "goles_contra": stmt.excluded.goles_contra,
                "diferencia_gol": stmt.excluded.diferencia_gol,
                "forma": stmt.excluded.forma,
                "updated_at": func.now(),
            },
        ).returning(Posicion)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def get_standings(
        self,
        id_competicion: int,
        temporada: int,
        grupo: str | None = None,
    ) -> list[Posicion]:
        stmt = (
            select(Posicion)
            .where(
                and_(
                    Posicion.id_competicion == id_competicion,
                    Posicion.temporada == temporada,
                )
            )
            .order_by(Posicion.grupo, Posicion.posicion)
        )

        if grupo:
            stmt = stmt.where(Posicion.grupo == grupo)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_competicion_temporada(
        self, id_competicion: int, temporada: int
    ) -> list[Posicion]:
        stmt = (
            select(Posicion)
            .where(
                and_(
                    Posicion.id_competicion == id_competicion,
                    Posicion.temporada == temporada,
                )
            )
            .order_by(Posicion.grupo, Posicion.posicion)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_latest_by_equipo(self, id_equipo: int) -> Posicion | None:
        """Posición más reciente del equipo en cualquier competición/temporada."""
        stmt = (
            select(Posicion)
            .options(selectinload(Posicion.competicion))
            .where(Posicion.id_equipo == id_equipo)
            .order_by(desc(Posicion.temporada), desc(Posicion.updated_at))
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_competicion_equipo(
        self, id_competicion: int, id_equipo: int, temporada: int
    ) -> Posicion | None:
        """Posición de un equipo en una competición/temporada específica."""
        stmt = (
            select(Posicion)
            .where(
                and_(
                    Posicion.id_competicion == id_competicion,
                    Posicion.id_equipo == id_equipo,
                    Posicion.temporada == temporada,
                )
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
