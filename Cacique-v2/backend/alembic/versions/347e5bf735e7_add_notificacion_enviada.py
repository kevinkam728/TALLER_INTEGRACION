"""add notificacion_enviada

Revision ID: 347e5bf735e7
Revises: 5143f92331b9
Create Date: 2026-12-17 18:28:12.332003

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "347e5bf735e7"
down_revision: str | None = "5143f92331b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notificacion_enviada",
        sa.Column("id_notificacion", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("id_usuario", sa.Integer(), nullable=False),
        sa.Column("id_partido", sa.Integer(), nullable=False),
        sa.Column("clave_evento", sa.String(length=100), nullable=False),
        sa.Column("canal", sa.String(length=20), server_default="telegram", nullable=False),
        sa.Column(
            "enviado_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["id_partido"],
            ["partido.id_partido"],
            name=op.f("fk_notificacion_enviada_id_partido_partido"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["id_usuario"],
            ["usuario.id_usuario"],
            name=op.f("fk_notificacion_enviada_id_usuario_usuario"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id_notificacion", name=op.f("pk_notificacion_enviada")),
        sa.UniqueConstraint(
            "id_usuario",
            "id_partido",
            "clave_evento",
            "canal",
            name="uq_notificacion_enviada_usuario_partido_evento_canal",
        ),
    )
    op.create_index(
        "ix_notificacion_enviada_id_partido",
        "notificacion_enviada",
        ["id_partido"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_notificacion_enviada_id_partido", table_name="notificacion_enviada")
    op.drop_table("notificacion_enviada")
