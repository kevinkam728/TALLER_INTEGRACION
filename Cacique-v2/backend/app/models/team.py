from sqlalchemy import (
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Equipo(Base):
    __tablename__ = "equipo"

    id_equipo: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    espn_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    escudo_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pais: Mapped[str] = mapped_column(String(100), nullable=False)
    estadio: Mapped[str | None] = mapped_column(String(100), nullable=True)
    director_tecnico: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Relationships
    jugadores: Mapped[list["Jugador"]] = relationship(back_populates="equipo", cascade="all, delete-orphan")
    partidos_local: Mapped[list["Juega"]] = relationship(
        back_populates="equipo",
        foreign_keys="Juega.id_equipo",
        primaryjoin="and_(Equipo.id_equipo==Juega.id_equipo, Juega.tipo=='local')",
        overlaps="partidos_visitante",
    )
    partidos_visitante: Mapped[list["Juega"]] = relationship(
        back_populates="equipo",
        foreign_keys="Juega.id_equipo",
        primaryjoin="and_(Equipo.id_equipo==Juega.id_equipo, Juega.tipo=='visitante')",
        overlaps="partidos_local",
    )
    posiciones: Mapped[list["Posicion"]] = relationship(back_populates="equipo")
    suscripciones: Mapped[list["UsuarioEquipoSub"]] = relationship(back_populates="equipo")
    noticias: Mapped[list["NoticiaEquipoSobre"]] = relationship(back_populates="equipo")

    __table_args__ = (
        Index("ix_equipo_espn_id", "espn_id"),
        Index("ix_equipo_pais", "pais"),
    )

    def __repr__(self) -> str:
        return f"<Equipo(id={self.id_equipo}, espn_id={self.espn_id}, nombre={self.nombre})>"