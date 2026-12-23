from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import NotificacionEnviada

CANAL_TELEGRAM = "telegram"


class NotificationRepository:
    """Persistencia de alertas ya enviadas para deduplicación."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def exists(
        self,
        id_usuario: int,
        id_partido: int,
        clave_evento: str,
        canal: str = CANAL_TELEGRAM,
    ) -> bool:
        stmt = select(NotificacionEnviada.id_notificacion).where(
            NotificacionEnviada.id_usuario == id_usuario,
            NotificacionEnviada.id_partido == id_partido,
            NotificacionEnviada.clave_evento == clave_evento,
            NotificacionEnviada.canal == canal,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def register(
        self,
        id_usuario: int,
        id_partido: int,
        clave_evento: str,
        canal: str = CANAL_TELEGRAM,
    ) -> bool:
        """Registra el envío; devuelve False si ya existía (idempotente)."""
        stmt = (
            insert(NotificacionEnviada)
            .values(
                id_usuario=id_usuario,
                id_partido=id_partido,
                clave_evento=clave_evento,
                canal=canal,
            )
            .on_conflict_do_nothing(
                constraint="uq_notificacion_enviada_usuario_partido_evento_canal"
            )
            .returning(NotificacionEnviada.id_notificacion)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none() is not None
