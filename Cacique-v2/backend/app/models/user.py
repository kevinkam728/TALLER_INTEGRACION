from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Usuario(Base):
    __tablename__ = "usuario"

    id_usuario: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    correo: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    contrasena_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    nombre_usuario: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    es_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'), default=True)
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    chat_id_telegram: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Relationships
    suscripciones: Mapped[list["UsuarioEquipoSub"]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan"
    )
    reportes: Mapped[list["Reporte"]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan"
    )
    reportes_moderacion: Mapped[list["ReporteModeracion"]] = relationship(
        back_populates="usuario", foreign_keys="[ReporteModeracion.id_usuario]"
    )

    __table_args__ = (
        Index("ix_usuario_correo", "correo"),
        Index("ix_usuario_nombre_usuario", "nombre_usuario"),
    )

    def __repr__(self) -> str:
        return f"<Usuario(id={self.id_usuario}, username={self.nombre_usuario}, admin={self.es_admin})>"


class UsuarioEquipoSub(Base):
    __tablename__ = "usuario_equipo_sub"

    id_usuario: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"),
        primary_key=True,
    )
    id_equipo: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("equipo.id_equipo", ondelete="CASCADE"),
        primary_key=True,
    )
    tipo_alerta: Mapped[str] = mapped_column(String(50), nullable=False, default="todos")
    chat_id_telegram: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Relationships
    usuario: Mapped["Usuario"] = relationship(back_populates="suscripciones")
    equipo: Mapped["Equipo"] = relationship(back_populates="suscripciones")

    def __repr__(self) -> str:
        return f"<UsuarioEquipoSub(usuario={self.id_usuario}, equipo={self.id_equipo}, alerta={self.tipo_alerta})>"
