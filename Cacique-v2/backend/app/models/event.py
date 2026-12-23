from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Evento(Base):
    __tablename__ = "evento"

    id_partido: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("partido.id_partido", ondelete="CASCADE"),
        primary_key=True,
    )
    nro_evento: Mapped[int] = mapped_column(Integer, primary_key=True, nullable=False)
    espn_event_key: Mapped[str] = mapped_column(String(150), nullable=False)
    tipo: Mapped[str] = mapped_column(String(50), nullable=False)  # gol, penal, en_contra, tarjeta_amarilla, tarjeta_roja, cambio, var
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    minuto: Mapped[int] = mapped_column(Integer, nullable=False)
    origen: Mapped[str] = mapped_column(String(20), nullable=False)  # local, visitante
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # Relationship
    partido: Mapped["Partido"] = relationship(back_populates="eventos")

    __table_args__ = (
        UniqueConstraint("id_partido", "espn_event_key", name="uq_evento_partido_espn_key"),
        Index("ix_evento_id_partido", "id_partido"),
        Index("ix_evento_minuto", "minuto"),
    )

    def __repr__(self) -> str:
        return f"<Evento(partido={self.id_partido}, nro={self.nro_evento}, tipo={self.tipo}, minuto={self.minuto})>"