"""backend/scripts/generar_hoja_de_datos.py — tabla de composición del conjunto de datos del modelo (plan B, MD-18), medida sobre los archivos locales.

Cuenta, por capa (histórico, «actual» y resultados propios en vivo) y por fuente: partidos, ligas, rango de fechas y cobertura de tiros y de cuotas. Solo lee; imprime
Markdown. La hoja `docs/backend/HOJA_DE_DATOS_MODELO.md` copia esta salida con su fecha.

Uso:  python backend/scripts/generar_hoja_de_datos.py
"""
from __future__ import annotations

import csv
import gzip
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CAPAS = {
    "histórico (`football-data/partidos.csv.gz`)": RAIZ / "backend" / "data" / "datos" / "football-data" / "partidos.csv.gz",
    "actual (`actual/resultados_actuales.csv.gz`)": RAIZ / "backend" / "data" / "datos" / "actual" / "resultados_actuales.csv.gz",
    "propios en vivo (`vivo/resultados_vivos.csv.gz`)": RAIZ / "backend" / "data" / "datos" / "vivo" / "resultados_vivos.csv.gz",
}


def leer(ruta: Path) -> list[dict]:
    if not ruta.exists():
        return []
    with gzip.open(ruta, "rt", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def pct(filas: list[dict], col: str) -> str:
    n = sum(1 for r in filas if r.get(col) not in ("", None))
    return f"{100 * n / len(filas):.1f} %" if filas else "n/d"


def tabla() -> str:
    salida = ["| Capa | Fuente | Partidos | Ligas | Desde | Hasta | Con tiros | Con cuotas de cierre |", "|---|---|---|---|---|---|---|---|"]
    for nombre, ruta in CAPAS.items():
        filas = leer(ruta)
        if not filas:
            salida.append(f"| {nombre} | (archivo ausente o vacío) | 0 | 0 | | | | |")
            continue
        for fuente, n in Counter(r.get("fuente") or "(sin fuente)" for r in filas).most_common():
            parte = [r for r in filas if (r.get("fuente") or "(sin fuente)") == fuente]
            fechas = sorted(r["fecha"] for r in parte if r["fecha"])
            salida.append(f"| {nombre} | {fuente} | {n} | {len({r['liga_codigo'] for r in parte})} | {fechas[0]} | {fechas[-1]} | {pct(parte, 'tiros_local')} | {pct(parte, 'ci_prom_h')} |")
    return "\n".join(salida)


if __name__ == "__main__":
    print(tabla())
