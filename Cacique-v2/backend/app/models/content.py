from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Reporte(Base):
    __tablename__ = "reporte"

    id_reporte: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_usuario: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"),
        nullable=False,
    )
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    estado: Mapped[str] = mapped_column(String(50), nullable=False, default="pendiente")

    # Relationship
    usuario: Mapped["Usuario"] = relationship(back_populates="reportes")

    __table_args__ = (
        Index("ix_reporte_usuario", "id_usuario"),
        Index("ix_reporte_fecha", "fecha"),
    )

    def __repr__(self) -> str:
        return f"<Reporte(id={self.id_reporte}, usuario={self.id_usuario}, estado={self.estado})>"


class ReporteModeracion(Base):
    __tablename__ = "reporte_moderacion"

    id_reporte: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_usuario: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("usuario.id_usuario", ondelete="SET NULL"),
        nullable=True,
    )
    tipo: Mapped[str] = mapped_column(String(30), nullable=False)  # fallo, dato_incorrecto, contenido, otro
    referencia: Mapped[str | None] = mapped_column(String(200), nullable=True)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    estado: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default="pendiente"
    )  # pendiente, en_revision, resuelto, descartado
    nota_admin: Mapped[str | None] = mapped_column(Text, nullable=True)
    creado_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    resuelto_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resuelto_por: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("usuario.id_usuario", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    usuario: Mapped["Usuario | None"] = relationship(
        back_populates="reportes_moderacion", foreign_keys=[id_usuario]
    )
    resuelto_por_usuario: Mapped["Usuario | None"] = relationship(
        foreign_keys=[resuelto_por]
    )

    __table_args__ = (
        Index("ix_reporte_moderacion_estado", "estado"),
        Index("ix_reporte_moderacion_tipo", "tipo"),
        Index("ix_reporte_moderacion_creado_at", "creado_at"),
        Index("ix_reporte_moderacion_id_usuario", "id_usuario"),
    )

    def __repr__(self) -> str:
        return f"<ReporteModeracion(id={self.id_reporte}, tipo={self.tipo}, estado={self.estado})>"


class Noticia(Base):
    __tablename__ = "noticia"

    id_noticia: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    contenido: Mapped[str] = mapped_column(Text, nullable=False)
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    external_url: Mapped[str | None] = mapped_column(String(500), unique=True, nullable=True)

    # Relationships
    equipos: Mapped[list["NoticiaEquipoSobre"]] = relationship(back_populates="noticia", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_noticia_fecha", "fecha"),
        Index("ix_noticia_external_url", "external_url"),
    )

    def __repr__(self) -> str:
        return f"<Noticia(id={self.id_noticia}, titulo={self.titulo[:50]})>"


class NoticiaEquipoSobre(Base):
    __tablename__ = "noticia_equipo_sobre"

    id_noticia: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("noticia.id_noticia", ondelete="CASCADE"),
        primary_key=True,
    )
    id_equipo: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("equipo.id_equipo", ondelete="CASCADE"),
        primary_key=True,
    )

    # Relationships
    noticia: Mapped["Noticia"] = relationship(back_populates="equipos")
    equipo: Mapped["Equipo"] = relationship(back_populates="noticias")

    def __repr__(self) -> str:
        return f"<NoticiaEquipoSobre(noticia={self.id_noticia}, equipo={self.id_equipo})>"