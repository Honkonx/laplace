"""backend/scripts/comprobar_paridad_web_pwa.py — guarda contra la divergencia entre el frontend y la PWA (plan C, DT-9).

Seis pantallas y componentes están copiados en `frontend/src` y `pwa/src` (Ligas, Liga, Equipo, Partido, Transparencia, SelectorTemporada). Para cada par se normaliza el texto (sin las líneas de
`import`, sin el contenido de `className` y con los espacios colapsados) y se calcula la diferencia que queda; de esa diferencia se guarda una huella en `backend/tests/paridad_web_pwa_base.json`.
`backend/tests/test_paridad_web_pwa.py` falla si la huella de algún par cambia: es decir, si alguien edita **una sola** de las dos copias. Si el cambio es intencional se regenera la línea base:

    python backend/scripts/comprobar_paridad_web_pwa.py --actualizar

Sin argumentos imprime, por par, cuántas líneas normalizadas difieren hoy.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
BASE = RAIZ / "backend" / "tests" / "paridad_web_pwa_base.json"
PARES = {
    "pages/Ligas.tsx": "src/pages/Ligas.tsx", "pages/Liga.tsx": "src/pages/Liga.tsx", "pages/Equipo.tsx": "src/pages/Equipo.tsx", "pages/Partido.tsx": "src/pages/Partido.tsx",
    "components/Transparencia.tsx": "src/components/Transparencia.tsx", "components/SelectorTemporada.tsx": "src/components/SelectorTemporada.tsx",
}


def normalizar(texto: str) -> list[str]:
    """Líneas comparables: sin imports, sin clases CSS (cada interfaz tiene su estilo) y con los espacios colapsados."""
    salida = []
    for linea in texto.replace("\r\n", "\n").split("\n"):
        if re.match(r"^\s*import\b", linea):
            continue
        linea = re.sub(r'className="[^"]*"', 'className=""', linea)
        linea = re.sub(r"className=\{`[^`]*`\}", "className={}", linea)
        linea = re.sub(r"\s+", " ", linea).strip()
        if linea:
            salida.append(linea)
    return salida


def diferencia(par: str) -> list[str]:
    a = normalizar((RAIZ / "frontend" / PARES[par]).read_text(encoding="utf-8"))
    b = normalizar((RAIZ / "pwa" / PARES[par]).read_text(encoding="utf-8"))
    return [l for l in difflib.unified_diff(a, b, lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]


def huella(par: str) -> dict:
    d = diferencia(par)
    return {"lineas_que_difieren": len(d), "huella": hashlib.sha256("\n".join(d).encode("utf-8")).hexdigest()[:16]}


def calcular() -> dict:
    return {par: huella(par) for par in sorted(PARES)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--actualizar", action="store_true", help="regenera la línea base (solo si la divergencia es intencional)")
    args = ap.parse_args()
    actual = calcular()
    if args.actualizar:
        BASE.write_text(json.dumps(actual, indent=1, sort_keys=True), encoding="utf-8")
        print(f"línea base escrita en {BASE.relative_to(RAIZ)}")
    for par, v in actual.items():
        print(f"{par}: {v['lineas_que_difieren']} líneas normalizadas difieren")
    return 0


if __name__ == "__main__":
    sys.exit(main())
