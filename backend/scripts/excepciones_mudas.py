"""Cuenta los `except Exception` de backend/api cuyo cuerpo no registra ni relanza (plan A, ING-2; antes `.qa/excepciones_mudas.py`).

Uso:  python backend/scripts/excepciones_mudas.py             lista los que hay (por archivo y línea)
      python backend/scripts/excepciones_mudas.py --base      reescribe backend/tests/excepciones_mudas_base.json con los actuales

Un `except` ancho que se traga el error sin dejar rastro oculta fallos reales. Hay 38 deliberados (devuelven el motivo o convierten el fallo en un resultado, `CD-1`); la prueba
`backend/tests/test_sin_excepciones_mudas_nuevas.py` impide que aparezca uno más: un `except` nuevo debe registrar (`log.warning`/`log.exception`...), relanzar o devolver su motivo.
Solo lee el código (no importa nada de `backend.api`).
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CODIGO = RAIZ / "backend" / "api"
BASE = RAIZ / "backend" / "tests" / "excepciones_mudas_base.json"
PALABRAS = ("log", "logger", "warning", "exception", "error", "debug", "info", "registrar", "anotar", "print")


def es_amplia(h: ast.ExceptHandler) -> bool:
    t = h.type
    return t is None or (isinstance(t, ast.Name) and t.id in ("Exception", "BaseException")) or (
        isinstance(t, ast.Tuple) and any(isinstance(e, ast.Name) and e.id in ("Exception", "BaseException") for e in t.elts))


def registra(h: ast.ExceptHandler) -> bool:
    for n in ast.walk(h):
        if isinstance(n, ast.Raise):
            return True
        if isinstance(n, ast.Call):
            f = n.func
            nombre = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            base = ast.unparse(f).lower()
            if nombre.lower() in PALABRAS or any(p in base for p in ("log.", "logger.", "logging.")):
                return True
    return False


def contar() -> tuple[int, list[dict]]:
    """(total de `except` anchos, los mudos como {archivo, linea, firma}). La firma no lleva el número de línea: sobrevive a que el archivo cambie por encima."""
    mudas: list[dict] = []
    total = 0
    for ruta in sorted(CODIGO.rglob("*.py")):
        texto = ruta.read_text(encoding="utf-8")
        try:
            arbol = ast.parse(texto)
        except SyntaxError:
            continue
        lineas = texto.splitlines()
        for n in ast.walk(arbol):
            if isinstance(n, ast.ExceptHandler) and es_amplia(n):
                total += 1
                if not registra(n):
                    cuerpo = ast.unparse(n.body[0])[:70] if n.body else ""
                    mudas.append({"archivo": ruta.relative_to(RAIZ).as_posix(), "linea": n.lineno, "firma": f"{lineas[n.lineno - 1].strip()[:110]} -> {cuerpo}"})
    return total, mudas


def main() -> int:
    total, mudas = contar()
    if "--base" in sys.argv:
        BASE.write_text(json.dumps({"total_anchos": total, "mudas": [{"archivo": m["archivo"], "firma": m["firma"]} for m in mudas]}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"línea base escrita: {len(mudas)} mudos de {total} anchos")
        return 0
    print(f"except anchos: {total} · sin registrar ni relanzar: {len(mudas)}")
    for m in mudas:
        print(f"{m['archivo']}:{m['linea']}  {m['firma']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
