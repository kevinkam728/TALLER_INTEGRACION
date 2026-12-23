"""Servicio de administración de usuarios."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Usuario
from app.repositories.user import UsuarioRepository


class AdminUsersService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.usuario_repo = UsuarioRepository(session)

    async def list_users(
        self,
        q: str | None = None,
        rol: str | None = None,
        activo: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Usuario], int]:
        """Lista usuarios con filtros y paginación."""
        stmt = select(Usuario)
        conditions = []

        if q:
            like = f"%{q}%"
            conditions.append((Usuario.nombre_usuario.ilike(like)) | (Usuario.correo.ilike(like)))
        if rol == "admin":
            conditions.append(Usuario.es_admin == True)  # noqa: E712
        elif rol == "user":
            conditions.append(Usuario.es_admin == False)  # noqa: E712
        if activo is not None:
            conditions.append(Usuario.activo == activo)

        if conditions:
            stmt = stmt.where(*conditions)

        count_stmt = select(func.count(Usuario.id_usuario))
        if conditions:
            count_stmt = count_stmt.where(*conditions)

        stmt = stmt.order_by(Usuario.fecha_registro.desc()).limit(limit).offset(offset)

        result = await self.session.execute(stmt)
        usuarios = list(result.scalars().all())

        total_result = await self.session.execute(count_stmt)
        total = total_result.scalar_one()

        return usuarios, total

    async def get_user(self, user_id: int) -> Usuario | None:
        """Obtiene un usuario por ID."""
        return await self.session.get(Usuario, user_id)

    async def update_user(
        self, user_id: int, es_admin: bool | None, activo: bool | None
    ) -> Usuario | None:
        """Actualiza rol y estado activo de un usuario."""
        usuario = await self.session.get(Usuario, user_id)
        if not usuario:
            return None

        if es_admin is not None:
            usuario.es_admin = es_admin
        if activo is not None:
            usuario.activo = activo

        await self.session.commit()
        await self.session.refresh(usuario)
        return usuario

    async def delete_user(self, user_id: int) -> bool:
        """Elimina un usuario y sus datos dependientes."""
        usuario = await self.session.get(Usuario, user_id)
        if not usuario:
            return False

        await self.session.delete(usuario)
        await self.session.commit()
        return True

    async def count_admins_activos(self) -> int:
        """Cuenta administradores activos."""
        stmt = select(func.count(Usuario.id_usuario)).where(
            Usuario.es_admin == True,  # noqa: E712
            Usuario.activo == True,  # noqa: E712
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()
