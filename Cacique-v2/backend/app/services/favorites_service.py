from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.models.user import UsuarioEquipoSub
from app.repositories.team import EquipoRepository
from app.repositories.user import UsuarioEquipoSubRepository, UsuarioRepository

# Valores permitidos para tipo_alerta de una suscripción favorita.
# `inicio` y `final` se mantienen por compatibilidad con registros viejos;
# `inicio_fin` los reemplaza en el selector moderno de la UI.
TIPOS_ALERTA_PERMITIDOS: frozenset[str] = frozenset(
    {
        "gol",
        "tarjeta",
        "inicio",
        "final",
        "inicio_fin",
        "probabilidad",
        "todos",
        "none",
    }
)

# Valores legacy que se normalizan visualmente a `inicio_fin` en el frontend.
_TIPOS_ALERTA_LEGACY: frozenset[str] = frozenset({"inicio", "final"})

MSG_TIPO_ALERTA_NO_PERMITIDO = "tipo_alerta no permitido"


class FavoritesService:
    """Lógica de negocio para favoritos de equipos (suscripciones usuario-equipo)."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.equipo_repo = EquipoRepository(session)
        self.sub_repo = UsuarioEquipoSubRepository(session)
        self.usuario_repo = UsuarioRepository(session)

    async def _chat_id_para_usuario(self, id_usuario: int) -> str | None:
        """Devuelve el chat_id_telegram del usuario si está vinculado."""
        usuario = await self.usuario_repo.get(id_usuario)
        if usuario is None:
            return None
        return (usuario.chat_id_telegram or "").strip() or None

    async def add_favorite(
        self,
        id_usuario: int,
        id_equipo: int,
        tipo_alerta: str = "todos",
        chat_id_telegram: str | None = None,
    ) -> UsuarioEquipoSub:
        """Agrega un equipo a favoritos del usuario (idempotente).

        Si no se pasa `chat_id_telegram` explícitamente y el usuario ya tiene
        Telegram vinculado, se hereda el `chat_id_telegram` del usuario.
        """
        # Validar que el usuario existe
        usuario = await self.usuario_repo.get(id_usuario)
        if usuario is None:
            raise NotFoundError("Usuario", id_usuario)

        # Validar que el equipo existe
        equipo = await self.equipo_repo.get(id_equipo)
        if equipo is None:
            raise NotFoundError("Equipo", id_equipo)

        # Heredar chat_id_telegram del usuario si no se pasa explícitamente
        if chat_id_telegram is None:
            chat_id_telegram = await self._chat_id_para_usuario(id_usuario)

        # Upsert idempotente (no duplica)
        sub = await self.sub_repo.upsert(
            id_usuario=id_usuario,
            id_equipo=id_equipo,
            tipo_alerta=tipo_alerta,
            chat_id_telegram=chat_id_telegram,
        )
        await self.session.commit()
        return sub

    async def remove_favorite(self, id_usuario: int, id_equipo: int) -> None:
        """Quita un equipo de favoritos del usuario."""
        # Validar que el equipo existe
        equipo = await self.equipo_repo.get(id_equipo)
        if equipo is None:
            raise NotFoundError("Equipo", id_equipo)

        # Buscar la suscripción
        stmt = select(UsuarioEquipoSub).where(
            UsuarioEquipoSub.id_usuario == id_usuario,
            UsuarioEquipoSub.id_equipo == id_equipo,
        )
        result = await self.session.execute(stmt)
        sub = result.scalar_one_or_none()

        if sub is None:
            raise NotFoundError("UsuarioEquipoSub", f"usuario={id_usuario}, equipo={id_equipo}")

        await self.session.delete(sub)
        await self.session.flush()
        await self.session.commit()

    async def list_favorites(self, id_usuario: int) -> list[UsuarioEquipoSub]:
        """Lista las suscripciones de equipos favoritos de un usuario."""
        # Validar que el usuario existe
        usuario = await self.usuario_repo.get(id_usuario)
        if usuario is None:
            raise NotFoundError("Usuario", id_usuario)

        return await self.sub_repo.get_by_usuario(id_usuario)

    async def set_tipo_alerta(
        self,
        id_usuario: int,
        id_equipo: int,
        tipo_alerta: str,
    ) -> UsuarioEquipoSub:
        """Actualiza el tipo_alerta de una suscripción favorita existente."""
        valor = (tipo_alerta or "").strip().lower()
        if valor not in TIPOS_ALERTA_PERMITIDOS:
            raise ValueError(MSG_TIPO_ALERTA_NO_PERMITIDO)

        # Validar que el equipo existe
        equipo = await self.equipo_repo.get(id_equipo)
        if equipo is None:
            raise NotFoundError("Equipo", id_equipo)

        # La suscripción debe existir (no se crea desde acá)
        sub = await self.sub_repo.get_sub_by_usuario_equipo(id_usuario, id_equipo)
        if sub is None:
            raise NotFoundError("UsuarioEquipoSub", f"usuario={id_usuario}, equipo={id_equipo}")

        sub.tipo_alerta = valor if valor != "none" else ""
        await self.session.flush()
        await self.session.commit()
        return sub

    async def vincular_telegram_usuario(
        self,
        id_usuario: int,
        chat_id_telegram: str,
    ) -> None:
        """Vincula Telegram a nivel de usuario.

        Actualiza `usuario.chat_id_telegram` y lo propaga a todas las filas
        existentes de `usuario_equipo_sub` del usuario, manteniéndolas
        sincronizadas.
        """
        usuario = await self.usuario_repo.get(id_usuario)
        if usuario is None:
            raise NotFoundError("Usuario", id_usuario)

        valor = (chat_id_telegram or "").strip() or None
        usuario.chat_id_telegram = valor

        # Sincronizar filas existentes de suscripciones del usuario
        subs = await self.sub_repo.get_by_usuario(id_usuario)
        for sub in subs:
            sub.chat_id_telegram = valor
            self.session.add(sub)

        await self.session.flush()
        await self.session.commit()

    async def desvincular_telegram_usuario(self, id_usuario: int) -> None:
        """Desvincula Telegram a nivel de usuario.

        Pone `usuario.chat_id_telegram = None` y lo propaga a todas las filas
        existentes de `usuario_equipo_sub` del usuario.
        """
        usuario = await self.usuario_repo.get(id_usuario)
        if usuario is None:
            raise NotFoundError("Usuario", id_usuario)

        usuario.chat_id_telegram = None

        subs = await self.sub_repo.get_by_usuario(id_usuario)
        for sub in subs:
            sub.chat_id_telegram = None
            self.session.add(sub)

        await self.session.flush()
        await self.session.commit()

    async def set_chat_id_telegram(
        self,
        id_usuario: int,
        id_equipo: int,
        chat_id_telegram: str | None,
    ) -> UsuarioEquipoSub:
        """Guarda/actualiza el chat_id_telegram en la suscripción favorita del equipo."""
        # Validar que el equipo existe
        equipo = await self.equipo_repo.get(id_equipo)
        if equipo is None:
            raise NotFoundError("Equipo", id_equipo)

        sub = await self.sub_repo.get_sub_by_usuario_equipo(id_usuario, id_equipo)
        if sub is None:
            raise NotFoundError("UsuarioEquipoSub", f"usuario={id_usuario}, equipo={id_equipo}")

        valor = (chat_id_telegram or "").strip() or None
        sub.chat_id_telegram = valor
        await self.session.flush()
        await self.session.commit()
        return sub

    async def desvincular_telegram(
        self,
        id_usuario: int,
        id_equipo: int,
    ) -> UsuarioEquipoSub:
        """Desvincula el chat_id_telegram de la suscripción favorita del equipo."""
        return await self.set_chat_id_telegram(id_usuario, id_equipo, None)

    async def get_telegram_status(self, id_usuario: int) -> dict:
        """Estado real de Telegram para el usuario (sin enviar mensajes).

        `bot_configurado` se deriva únicamente de la presencia de
        TELEGRAM_BOT_TOKEN en settings. `vinculado` indica si el usuario tiene
        `chat_id_telegram` en la tabla `usuario`.
        """
        usuario = await self.usuario_repo.get(id_usuario)
        if usuario is None:
            raise NotFoundError("Usuario", id_usuario)

        chat_id = (usuario.chat_id_telegram or "").strip() or None
        return {
            "bot_configurado": bool(settings.telegram_bot_token),
            "vinculado": chat_id is not None,
            "chat_id_telegram": chat_id,
        }
