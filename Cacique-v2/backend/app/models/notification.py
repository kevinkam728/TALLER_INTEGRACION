from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class NotificacionEnviada(Base):
    __tablename__ = "notificacion_enviada"

    id_notificacion: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_usuario: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"),
        nullable=False,
    )
    id_partido: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("partido.id_partido", ondelete="CASCADE"),
        nullable=False,
    )
    clave_evento: Mapped[str] = mapped_column(String(100), nullable=False)
    canal: Mapped[str] = mapped_column(
        String(20), nullable=False, default="telegram", server_default="telegram"
    )
    enviado_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "id_usuario",
            "id_partido",
            "clave_evento",
            "canal",
            name="uq_notificacion_enviada_usuario_partido_evento_canal",
        ),
        Index("ix_notificacion_enviada_id_partido", "id_partido"),
    )

    def __repr__(self) -> str:
        return (
            f"<NotificacionEnviada(usuario={self.id_usuario}, partido={self.id_partido}, "
            f"evento={self.clave_evento}, canal={self.canal})>"
        )
