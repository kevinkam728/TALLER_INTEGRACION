from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Posicion(Base):
    __tablename__ = "posicion"

    id_posicion: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_competicion: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("competicion.id_competicion", ondelete="CASCADE"),
        nullable=False,
    )
    id_equipo: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("equipo.id_equipo", ondelete="CASCADE"),
        nullable=False,
    )
    temporada: Mapped[int] = mapped_column(Integer, nullable=False)
    grupo: Mapped[str] = mapped_column(String(100), nullable=False, default="General")
    posicion: Mapped[int] = mapped_column(Integer, nullable=False)
    puntos: Mapped[int] = mapped_column(Integer, nullable=False)
    jugados: Mapped[int] = mapped_column(Integer, nullable=False)
    ganados: Mapped[int] = mapped_column(Integer, nullable=False)
    empatados: Mapped[int] = mapped_column(Integer, nullable=False)
    perdidos: Mapped[int] = mapped_column(Integer, nullable=False)
    goles_favor: Mapped[int] = mapped_column(Integer, nullable=False)
    goles_contra: Mapped[int] = mapped_column(Integer, nullable=False)
    diferencia_gol: Mapped[int] = mapped_column(Integer, nullable=False)
    forma: Mapped[str | None] = mapped_column(String(20), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # Relationships
    competicion: Mapped["Competicion"] = relationship(back_populates="posiciones")
    equipo: Mapped["Equipo"] = relationship(back_populates="posiciones")

    __table_args__ = (
        UniqueConstraint("id_competicion", "temporada", "grupo", "id_equipo", name="uq_posicion_comp_temporada_grupo_equipo"),
        Index("ix_posicion_competicion_temporada", "id_competicion", "temporada"),
        Index("ix_posicion_equipo", "id_equipo"),
    )

    def __repr__(self) -> str:
        return f"<Posicion(comp={self.id_competicion}, equipo={self.id_equipo}, pos={self.posicion}, pts={self.puntos})>"