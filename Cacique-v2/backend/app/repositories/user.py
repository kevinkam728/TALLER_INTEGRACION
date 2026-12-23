from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Usuario, UsuarioEquipoSub
from app.repositories.base import BaseRepository


class UsuarioRepository(BaseRepository[Usuario]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, Usuario)

    async def get_by_email(self, correo: str) -> Usuario | None:
        stmt = select(Usuario).where(Usuario.correo == correo)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_username(self, nombre_usuario: str) -> Usuario | None:
        stmt = select(Usuario).where(Usuario.nombre_usuario == nombre_usuario)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()


class UsuarioEquipoSubRepository(BaseRepository[UsuarioEquipoSub]):
    def __init__(self, session: AsyncSession):
        super().__init__(session, UsuarioEquipoSub)

    async def upsert(
        self,
        id_usuario: int,
        id_equipo: int,
        tipo_alerta: str = "todos",
        chat_id_telegram: str | None = None,
    ) -> UsuarioEquipoSub:
        stmt = insert(UsuarioEquipoSub).values(
            id_usuario=id_usuario,
            id_equipo=id_equipo,
            tipo_alerta=tipo_alerta,
            chat_id_telegram=chat_id_telegram,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["id_usuario", "id_equipo"],
            set_={
                "tipo_alerta": stmt.excluded.tipo_alerta,
                "chat_id_telegram": stmt.excluded.chat_id_telegram,
            },
        ).returning(UsuarioEquipoSub)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one()

    async def get_by_usuario(self, id_usuario: int) -> list[UsuarioEquipoSub]:
        stmt = select(UsuarioEquipoSub).where(UsuarioEquipoSub.id_usuario == id_usuario)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_subscribers_for_equipo(self, id_equipo: int) -> list[UsuarioEquipoSub]:
        stmt = select(UsuarioEquipoSub).where(UsuarioEquipoSub.id_equipo == id_equipo)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_equipos_with_usuarios(
        self, ids_equipo: list[int]
    ) -> list[tuple[UsuarioEquipoSub, Usuario]]:
        """Suscripciones de los equipos indicados junto con su usuario."""
        stmt = (
            select(UsuarioEquipoSub, Usuario)
            .join(Usuario, Usuario.id_usuario == UsuarioEquipoSub.id_usuario)
            .where(UsuarioEquipoSub.id_equipo.in_(ids_equipo))
        )
        result = await self.session.execute(stmt)
        return [(row[0], row[1]) for row in result.all()]

    async def get_sub_by_usuario_equipo(
        self, id_usuario: int, id_equipo: int
    ) -> UsuarioEquipoSub | None:
        stmt = select(UsuarioEquipoSub).where(
            and_(
                UsuarioEquipoSub.id_usuario == id_usuario,
                UsuarioEquipoSub.id_equipo == id_equipo,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
