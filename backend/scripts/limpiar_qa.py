"""Limpia las carpetas temporales de pytest que se acumulan en `.qa/`.

Cada corrida de la suite usa un `--basetemp` con nombre nuevo (`bt_*`) y deja unos 0,8 GB; con 644 acumuladas `.qa/` llegó a 44 GB (2026-11-24).
Por defecto solo informa. Con `--aplicar` borra las `bt_*` y `pt_*` salvo las `--conservar` más recientes (3 por defecto).
Nunca toca otras carpetas de `.qa/` (máquina del tiempo, bases de ensayo, hechos, registros).

    python backend/scripts/limpiar_qa.py                # informa qué borraría
    python backend/scripts/limpiar_qa.py --aplicar      # borra
"""
from __future__ import annotations

import argparse
import os
import shutil
import stat
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PREFIJOS = ("bt_", "pt_")


def candidatas(qa: Path, conservar: int) -> list[Path]:
    """Carpetas `bt_*` y `pt_*` de `qa`, sin las `conservar` más recientes de cada prefijo (por fecha de modificación)."""
    elegidas: list[Path] = []
    for prefijo in PREFIJOS:
        carpetas = sorted((p for p in qa.glob(f"{prefijo}*") if p.is_dir() and not p.is_symlink()), key=lambda p: p.stat().st_mtime, reverse=True)
        elegidas.extend(carpetas[max(conservar, 0):])
    return elegidas


def _quitar_solo_lectura(funcion, ruta, _info) -> None:
    os.chmod(ruta, stat.S_IWRITE)  # noqa: PTH101 — en Windows pytest deja archivos de solo lectura
    funcion(ruta)


def main(argumentos: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aplicar", action="store_true", help="borra de verdad (sin esto solo informa)")
    ap.add_argument("--conservar", type=int, default=3, help="cuántas carpetas más recientes de cada prefijo se dejan (3)")
    ap.add_argument("--qa", type=Path, default=RAIZ / ".qa", help="carpeta a limpiar (por defecto .qa/ del repo)")
    args = ap.parse_args(argumentos)
    if not args.qa.is_dir():
        print(f"No existe {args.qa}")
        return 1
    lista = candidatas(args.qa, args.conservar)
    print(f"{len(lista)} carpetas bt_/pt_ para borrar en {args.qa} (se conservan las {args.conservar} más recientes de cada prefijo)")
    if not args.aplicar:
        print("Solo informe: agrega --aplicar para borrar.")
        return 0
    for carpeta in lista:
        shutil.rmtree(carpeta, onerror=_quitar_solo_lectura)
    print(f"Borradas {len(lista)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
