"""Las fechas de partido se guardan siempre como AAAA-MM-DD.

Hallazgo medido el 2026-12-02 sobre la base real: 70 filas en 4 tablas tenían AAAAMMDD (el formato de la cascada de fixtures) y un filtro por texto como
`fecha_partido <= '2026-11-30'` las dejaba fuera en silencio (porque '2' > '-' al comparar texto). Los escritores ya normalizan (`services/fechas_bd.py`); esta migración
convierte lo ya guardado. `fixture_id_cache.fecha` NO se toca: es la clave con la que la fuente entrega el día y allí AAAAMMDD es el formato correcto.

Es una normalización de datos: no se puede deshacer (el formato corto no se recuerda por fila), por eso `downgrade` no hace nada.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b4d6f8a0c2e5"
down_revision: Union[str, None] = "a3c5e7f9b1d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNAS = (
    ("pronosticos_experimentales", "fecha_partido"),
    ("jobs", "fecha_partido"),
    ("historial_predicciones_web", "fecha"),
    ("predicciones_variantes_agente", "fecha"),
)
_COMPACTA = re.compile(r"^(\d{4})(\d{2})(\d{2})$")


def _iso(valor: str) -> str | None:
    """AAAA-MM-DD si `valor` es un día real en formato AAAAMMDD; None si no (una basura no se «arregla» adivinando)."""
    m = _COMPACTA.match(valor)
    if not m:
        return None
    try:
        return date(*(int(g) for g in m.groups())).isoformat()
    except ValueError:
        return None


def upgrade() -> None:
    conexion = op.get_bind()
    for tabla, columna in COLUMNAS:
        # Pocos valores distintos (fechas): se convierten uno a uno, igual en SQLite y en PostgreSQL.
        for (valor,) in conexion.execute(sa.text(f'SELECT DISTINCT "{columna}" FROM "{tabla}" WHERE length("{columna}") = 8 AND "{columna}" NOT LIKE \'%-%\'')).fetchall():
            nuevo = _iso(str(valor))
            if nuevo is not None:
                conexion.execute(sa.text(f'UPDATE "{tabla}" SET "{columna}" = :nuevo WHERE "{columna}" = :viejo'), {"nuevo": nuevo, "viejo": valor})


def downgrade() -> None:
    """Sin marcha atrás: ver el docstring."""
