from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Partido(Base):
    __tablename__ = "partido"

    id_partido: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_competicion: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("competicion.id_competicion", ondelete="CASCADE"),
        nullable=False,
    )
    espn_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    hora_inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    estado: Mapped[str] = mapped_column(String(50), nullable=False)  # programado, en_juego, medio_tiempo, finalizado, postergado, cancelado
    resultado_local: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resultado_visitante: Mapped[int | None] = mapped_column(Integer, nullable=True)
    minuto_juego: Mapped[int | None] = mapped_column(Integer, nullable=True)
    arbitro: Mapped[str | None] = mapped_column(String(100), nullable=True)
    jornada: Mapped[str | None] = mapped_column(String(100), nullable=True)
    detalles_avanzados: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    enriquecido_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    competicion: Mapped["Competicion"] = relationship(back_populates="partidos")
    juega: Mapped[list["Juega"]] = relationship(back_populates="partido", cascade="all, delete-orphan")
    eventos: Mapped[list["Evento"]] = relationship(back_populates="partido", cascade="all, delete-orphan")
    historial: Mapped[list["Historial"]] = relationship(back_populates="partido", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_partido_hora_inicio", "hora_inicio"),
        Index("ix_partido_estado_hora_inicio", "estado", "hora_inicio"),
        Index("ix_partido_espn_id", "espn_id"),
        Index("ix_partido_id_competicion", "id_competicion"),
    )

    def __repr__(self) -> str:
        return f"<Partido(id={self.id_partido}, espn_id={self.espn_id}, estado={self.estado})>"


class Juega(Base):
    __tablename__ = "juega"

    id_equipo: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("equipo.id_equipo", ondelete="CASCADE"),
        primary_key=True,
    )
    id_partido: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("partido.id_partido", ondelete="CASCADE"),
        primary_key=True,
    )
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)  # local, visitante

    # Relationships
    equipo: Mapped["Equipo"] = relationship(back_populates="partidos_local")
    partido: Mapped["Partido"] = relationship(back_populates="juega")

    __table_args__ = (
        UniqueConstraint("id_partido", "tipo", name="uq_juega_partido_tipo"),
        Index("ix_juega_id_partido", "id_partido"),
    )

    def __repr__(self) -> str:
        return f"<Juega(partido={self.id_partido}, equipo={self.id_equipo}, tipo={self.tipo})>"