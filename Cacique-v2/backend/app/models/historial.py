from datetime import datetime

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Historial(Base):
    __tablename__ = "historial"

    id_partido: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("partido.id_partido", ondelete="CASCADE"),
        primary_key=True,
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        primary_key=True,
        nullable=False,
    )
    prob_local: Mapped[float] = mapped_column(Float, nullable=False)
    prob_visitante: Mapped[float] = mapped_column(Float, nullable=False)
    prob_empate: Mapped[float] = mapped_column(Float, nullable=False)

    # Relationship
    partido: Mapped["Partido"] = relationship(back_populates="historial")

    __table_args__ = (
        Index("ix_historial_id_partido_timestamp", "id_partido", "timestamp"),
    )

    def __repr__(self) -> str:
        return f"<Historial(partido={self.id_partido}, ts={self.timestamp}, local={self.prob_local:.2f}, empate={self.prob_empate:.2f}, visitante={self.prob_visitante:.2f})>"