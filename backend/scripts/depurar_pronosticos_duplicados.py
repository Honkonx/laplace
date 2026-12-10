"""Quita los pronósticos experimentales duplicados SIN resultado (mismo partido y variante): conserva el más antiguo.

Por defecto solo informa (no escribe). `--aplicar` borra y exige `--base <ruta>` explícita: nunca toma la base real por omisión (database-safety.md).
Idempotente: una segunda corrida no encuentra nada. Afecta solo a filas con `resultado_real` vacío; las evaluadas no se tocan.
Uso: python backend/scripts/depurar_pronosticos_duplicados.py --base <copia.db> [--aplicar]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys

SQL_DUPLICADOS = """
SELECT id FROM pronosticos_experimentales p
WHERE resultado_real IS NULL AND id NOT IN (
    SELECT MIN(id) FROM pronosticos_experimentales WHERE resultado_real IS NULL GROUP BY partido_id, variante)
"""


def depurar(ruta: str, aplicar: bool) -> int:
    con = sqlite3.connect(ruta)
    try:
        ids = [r[0] for r in con.execute(SQL_DUPLICADOS)]
        if aplicar and ids:
            con.executemany("DELETE FROM pronosticos_experimentales WHERE id = ?", [(i,) for i in ids])
            con.commit()
        return len(ids)
    finally:
        con.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True)
    ap.add_argument("--aplicar", action="store_true")
    a = ap.parse_args(argv)
    n = depurar(a.base, a.aplicar)
    print(f"{'borradas' if a.aplicar else 'a borrar (solo informe)'}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
