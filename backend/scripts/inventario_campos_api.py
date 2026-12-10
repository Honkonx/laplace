"""Inventario de campos de las cargas de las APIs: qué entrega cada fuente (según lo que ya está guardado o muestreado), cuántas veces aparece cada campo y si el código lo usa.

Solo lectura: abre la base con `mode=ro` y nunca llama a ninguna API. Fuentes de cargas:
  - tablas con JSON de la base (stats_cache por tipo, analisis_modulos por módulo, snapshots del laboratorio, estado vivo del modelo, historial web);
  - un directorio de muestras crudas (`--muestras DIR`): cada `*.json` es una respuesta de un proveedor (el nombre del archivo es el rótulo).

Uso (desde la raíz del repositorio):
    python backend/scripts/inventario_campos_api.py                     # lee backend/db/bot_deportivo.db
    python backend/scripts/inventario_campos_api.py --muestras .qa/muestras_api --salida .qa/inventario.md

Cada fila es una ruta de campo (con `[]` por cada lista): en cuántas cargas aparece, de qué tipo es y si su nombre aparece como texto entre comillas en `backend/api` (excluye pruebas). Es una señal de USO, no una prueba:
un nombre genérico como `id` o `name` aparece siempre y marca «usado» aunque esa ruta concreta no se lea; por eso se muestra también cuántos archivos lo nombran."""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
# Solo nombres que de verdad guardan un secreto: `key` a secas es un identificador en muchas APIs (casas de apuestas, mercados).
SECRETO = re.compile(r"(api[_-]?key|apikey|token|secret|password|passwd|clave|authorization|bearer)", re.I)
# (tabla, columna con JSON, columna que rotula el tipo o None). Se omite `ml_estado_vivo`: es estado interno del modelo con claves dinámicas (nombres de equipos), no una carga de una API.
TABLAS_JSON = (
    ("stats_cache", "datos_json", "tipo"),
    ("analisis_modulos", "datos_json", "modulo"),
    ("pronosticos_experimentales", "datos_json", "variante"),
    ("historial_predicciones_web", "resultado_json", None),
)


def aplanar(valor, ruta: str, salida: dict) -> None:
    """Registra cada hoja con su ruta; las listas colapsan sus índices a `[]`."""
    if isinstance(valor, dict):
        if not valor:
            salida[ruta or "(raíz)"].append("{}")
        for k, v in valor.items():
            aplanar(v, f"{ruta}.{k}" if ruta else str(k), salida)
    elif isinstance(valor, list):
        if not valor:
            salida[ruta + "[]"].append("[]")
        for v in valor[:200]:  # tope: una carga con miles de elementos no cambia el esquema
            aplanar(v, ruta + "[]", salida)
    else:
        salida[ruta].append(valor)


def tipo_de(valores: list) -> str:
    tipos = Counter(type(v).__name__ if v is not None else "null" for v in valores)
    return "/".join(t for t, _ in tipos.most_common(3))


def ejemplo_de(ruta: str, valores: list) -> str:
    if SECRETO.search(ruta):
        return "(oculto)"
    for v in valores:
        if v not in (None, "", [], {}):
            return str(v).replace("|", "/").replace("\n", " ")[:36]
    return ""


def indice_de_uso(carpeta: Path) -> dict[str, int]:
    """Cuántos archivos de `backend/api` (sin pruebas) nombran cada texto entre comillas simples o dobles."""
    nombres: dict[str, set] = defaultdict(set)
    patron = re.compile(r"""["']([A-Za-z_][A-Za-z0-9_]{0,40})["']""")
    for archivo in carpeta.rglob("*.py"):
        if "tests" in archivo.parts or "alembic" in archivo.parts or "__pycache__" in archivo.parts:
            continue
        try:
            texto = archivo.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in patron.finditer(texto):
            nombres[m.group(1)].add(archivo.name)
    return {k: len(v) for k, v in nombres.items()}


def cargar_base(ruta_db: Path) -> dict[str, list]:
    cargas: dict[str, list] = defaultdict(list)
    con = sqlite3.connect(f"file:{ruta_db.as_posix()}?mode=ro", uri=True)
    for tabla, col, rotulo in TABLAS_JSON:
        try:
            consulta = f'select "{col}"' + (f', "{rotulo}"' if rotulo else ", ''") + f' from "{tabla}" where "{col}" is not null'
            for fila in con.execute(consulta):
                try:
                    carga = json.loads(fila[0])
                except (TypeError, ValueError):
                    continue
                cargas[f"{tabla}:{fila[1]}" if fila[1] else tabla].append(carga)
        except sqlite3.Error as exc:
            print(f"(aviso) {tabla}: {exc}", file=sys.stderr)
    con.close()
    return cargas


def cargar_muestras(carpeta: Path) -> dict[str, list]:
    cargas: dict[str, list] = defaultdict(list)
    for archivo in sorted(carpeta.rglob("*.json")):
        try:
            carga = json.loads(archivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print(f"(aviso) no se pudo leer {archivo.name}", file=sys.stderr)
            continue
        cargas[f"muestra:{archivo.stem}"].append(carga)  # recién aquí: una muestra ilegible no deja un origen vacío
    return cargas


def informe(cargas: dict[str, list], uso: dict[str, int]) -> str:
    salida = ["# Inventario de campos de las cargas de las APIs\n"]
    resumen = ["| Origen | Cargas | Campos (hojas) | Con nombre usado en el código | Sin uso aparente |", "|---|---:|---:|---:|---:|"]
    cuerpos = []
    for origen in sorted(cargas):
        campos: dict[str, list] = defaultdict(list)
        for carga in cargas[origen]:
            aplanar(carga, "", campos)
        presentes = Counter()
        for carga in cargas[origen]:
            una: dict[str, list] = defaultdict(list)
            aplanar(carga, "", una)
            presentes.update(una.keys())
        filas, usados = [], 0
        for ruta in sorted(campos):
            hoja = re.sub(r"\[\]$", "", ruta).split(".")[-1].split("[]")[-1]
            n_usos = uso.get(hoja, 0)
            usados += 1 if n_usos else 0
            filas.append(f"| `{ruta}` | {presentes[ruta]}/{len(cargas[origen])} | {tipo_de(campos[ruta])} | {n_usos} | {ejemplo_de(ruta, campos[ruta])} |")
        resumen.append(f"| `{origen}` | {len(cargas[origen])} | {len(campos)} | {usados} | {len(campos) - usados} |")
        cuerpos.append(f"\n## `{origen}` — {len(cargas[origen])} cargas, {len(campos)} campos\n\n| Campo | Presente | Tipo | Archivos que nombran la hoja | Ejemplo |\n|---|---:|---|---:|---|\n" + "\n".join(filas))
    return "\n".join(salida + resumen) + "\n" + "\n".join(cuerpos) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(RAIZ / "backend" / "db" / "bot_deportivo.db"), help="base SQLite (se abre solo lectura)")
    ap.add_argument("--muestras", help="directorio con respuestas crudas *.json de los proveedores")
    ap.add_argument("--salida", help="archivo .md de salida (por omisión, la pantalla)")
    args = ap.parse_args()
    cargas: dict[str, list] = {}
    if Path(args.db).exists():
        cargas.update(cargar_base(Path(args.db)))
    if args.muestras and Path(args.muestras).is_dir():
        cargas.update(cargar_muestras(Path(args.muestras)))
    if not cargas:
        print("No hay cargas que inventariar (¿existe la base o el directorio de muestras?).")
        return 1
    texto = informe(cargas, indice_de_uso(RAIZ / "backend" / "api"))
    if args.salida:
        Path(args.salida).write_text(texto, encoding="utf-8")
        print(f"escrito: {args.salida} ({len(cargas)} orígenes)")
    else:
        print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
