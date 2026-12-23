from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Competicion(Base):
    __tablename__ = "competicion"

    id_competicion: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    espn_slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    temporada: Mapped[int] = mapped_column(Integer, nullable=False)
    pais: Mapped[str] = mapped_column(String(100), nullable=False)
    logo_url: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Relationships
    liga: Mapped["Liga"] = relationship(back_populates="competicion", uselist=False, cascade="all, delete-orphan")
    copa: Mapped["Copa"] = relationship(back_populates="competicion", uselist=False, cascade="all, delete-orphan")
    partidos: Mapped[list["Partido"]] = relationship(back_populates="competicion")
    posiciones: Mapped[list["Posicion"]] = relationship(back_populates="competicion")

    __table_args__ = (
        Index("ix_competicion_espn_slug", "espn_slug"),
        Index("ix_competicion_temporada", "temporada"),
    )

    def __repr__(self) -> str:
        return f"<Competicion(id={self.id_competicion}, slug={self.espn_slug}, nombre={self.nombre})>"


class Liga(Base):
    __tablename__ = "liga"

    id_competicion: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("competicion.id_competicion", ondelete="CASCADE"),
        primary_key=True,
    )
    cantidad_fechas: Mapped[int | None] = mapped_column(Integer, nullable=True)
    formato_texto: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationship
    competicion: Mapped["Competicion"] = relationship(back_populates="liga")

    def __repr__(self) -> str:
        return f"<Liga(id_competicion={self.id_competicion}, fechas={self.cantidad_fechas})>"


class Copa(Base):
    __tablename__ = "copa"

    id_competicion: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("competicion.id_competicion", ondelete="CASCADE"),
        primary_key=True,
    )
    existen_vueltas: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Relationship
    competicion: Mapped["Competicion"] = relationship(back_populates="copa")

    def __repr__(self) -> str:
        return f"<Copa(id_competicion={self.id_competicion}, vueltas={self.existen_vueltas})>"