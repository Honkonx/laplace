"""Coordinador operativo: eventos (`ops_eventos`) y estado compartido (`ops_estado`: latido, cuotas, revisiones del modelo) (OP-3)."""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e1a3c5e7a9b4"
down_revision: Union[str, None] = "d0f2a4c6e8b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ops_eventos",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("clave", sa.String(length=96), nullable=False),
        sa.Column("nivel", sa.String(length=10), nullable=False),
        sa.Column("estado", sa.String(length=10), nullable=False, server_default="abierto"),
        sa.Column("titulo", sa.String(length=160), nullable=False),
        sa.Column("detalle", sa.Text(), nullable=True),
        sa.Column("veces", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sanos", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("primera_vez", sa.String(length=24), nullable=False),
        sa.Column("ultima_vez", sa.String(length=24), nullable=False),
        sa.Column("resuelto_en", sa.String(length=24), nullable=True),
        sa.Column("avisado_en", sa.String(length=24), nullable=True),
        sa.Column("nivel_avisado", sa.String(length=10), nullable=True),
        sa.Column("accion", sa.Text(), nullable=True),
        sa.Column("accion_en", sa.String(length=24), nullable=True),
        sa.Column("pendiente", sa.String(length=40), nullable=True),
        sa.Column("decision", sa.String(length=10), nullable=True),
    )
    op.create_index("ix_ops_eventos_clave", "ops_eventos", ["clave"])
    op.create_index("ix_ops_eventos_estado", "ops_eventos", ["estado"])
    op.create_table(
        "ops_estado",
        sa.Column("clave", sa.String(length=64), primary_key=True),
        sa.Column("valor_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("actualizado_en", sa.String(length=24), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ops_estado")
    op.drop_table("ops_eventos")
