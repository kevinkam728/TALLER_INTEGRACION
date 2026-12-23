from sqlalchemy import (
    JSON,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Jugador(Base):
    __tablename__ = "jugador"

    id_jugador: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_equipo: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("equipo.id_equipo", ondelete="CASCADE"),
        nullable=False,
    )
    espn_id: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    posicion: Mapped[str | None] = mapped_column(String(50), nullable=True)
    nacionalidad: Mapped[str | None] = mapped_column(String(100), nullable=True)
    estadisticas_temporada: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Relationship
    equipo: Mapped["Equipo"] = relationship(back_populates="jugadores")

    __table_args__ = (
        Index("ix_jugador_espn_id", "espn_id"),
        Index("ix_jugador_id_equipo", "id_equipo"),
        Index("ix_jugador_nombre", "nombre"),
    )

    def __repr__(self) -> str:
        return f"<Jugador(id={self.id_jugador}, nombre={self.nombre}, equipo_id={self.id_equipo})>"