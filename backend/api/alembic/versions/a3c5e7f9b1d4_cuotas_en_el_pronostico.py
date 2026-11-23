"""Cuotas 1X2 del momento junto al pronóstico del laboratorio (`pronosticos_experimentales`): permiten comparar el modelo con el mercado sin margen (plan B, MD-12b)."""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a3c5e7f9b1d4"
down_revision: Union[str, None] = "e1a3c5e7a9b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLA = "pronosticos_experimentales"
COLUMNAS = ("cuota_local", "cuota_empate", "cuota_visitante")


def upgrade() -> None:
    with op.batch_alter_table(TABLA) as lote:
        for nombre in COLUMNAS:
            lote.add_column(sa.Column(nombre, sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table(TABLA) as lote:
        for nombre in reversed(COLUMNAS):
            lote.drop_column(nombre)
