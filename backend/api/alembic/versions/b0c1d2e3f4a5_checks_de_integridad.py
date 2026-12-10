"""CHECK de integridad: probabilidades en [0, 1], goles no negativos y ganador válido

Revision ID: b0c1d2e3f4a5
Revises: b4d6f8a0c2e5
Create Date: 2026-12-09

Hasta ahora ningún invariante vivía en el esquema: solo en el código y las pruebas. Una copia de solo lectura de la
base real (83 observaciones, 1 572 resultados) no tenía ninguna fila fuera de estas reglas. SQLite recrea la tabla
(`batch_alter_table`).
"""
from alembic import op

revision = "b0c1d2e3f4a5"
down_revision = "b4d6f8a0c2e5"
branch_labels = None
depends_on = None

_EXPERIMENTALES = {
    "ck_pronostico_exp_prob_local": "prob_local IS NULL OR (prob_local >= 0 AND prob_local <= 1)",
    "ck_pronostico_exp_prob_empate": "prob_empate IS NULL OR (prob_empate >= 0 AND prob_empate <= 1)",
    "ck_pronostico_exp_prob_visitante": "prob_visitante IS NULL OR (prob_visitante >= 0 AND prob_visitante <= 1)",
    "ck_pronostico_exp_goles_real": "(goles_local_real IS NULL OR goles_local_real >= 0) AND (goles_visitante_real IS NULL OR goles_visitante_real >= 0)",
}
_RESULTADOS = {
    "ck_resultado_goles": "(goles_local IS NULL OR goles_local >= 0) AND (goles_visitante IS NULL OR goles_visitante >= 0)",
    "ck_resultado_ganador": "ganador IS NULL OR ganador IN ('local', 'empate', 'visitante')",
}


def upgrade() -> None:
    for tabla, reglas in (("pronosticos_experimentales", _EXPERIMENTALES), ("resultados_partidos", _RESULTADOS)):
        with op.batch_alter_table(tabla) as lote:
            for nombre, condicion in reglas.items():
                lote.create_check_constraint(nombre, condicion)


def downgrade() -> None:
    for tabla, reglas in (("pronosticos_experimentales", _EXPERIMENTALES), ("resultados_partidos", _RESULTADOS)):
        with op.batch_alter_table(tabla) as lote:
            for nombre in reglas:
                lote.drop_constraint(nombre, type_="check")
