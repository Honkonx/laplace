"""Corre TODA la verificación local a la vez: backend (pytest en paralelo con xdist), agentes, web y PWA (vitest) y los recorridos e2e en un navegador real (`correr_e2e.py`).

Uso (desde la raiz del repositorio):
    python backend/scripts/correr_suite.py                 # las cuatro, todo junto
    python backend/scripts/correr_suite.py --solo backend  # una o varias: backend, agentes, web, pwa
    python backend/scripts/correr_suite.py --trabajadores 4

Cada parte escribe su salida completa en `.qa/suite/<parte>.log` y al final se imprime una tabla con el resultado y el tiempo de cada una y el tiempo total de pared.
Sale con 0 solo si TODAS las partes salen con 0. Cada parte usa su propio `--basetemp` (el `pytest.ini` trae uno comun que pytest borra al arrancar y chocaria entre partes)."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SALIDAS = RAIZ / ".qa" / "suite"


@dataclass
class Parte:
    nombre: str
    comando: list[str]
    carpeta: Path = RAIZ
    inicio: float = 0.0
    fin: float = 0.0
    proceso: subprocess.Popen | None = field(default=None, repr=False)

    @property
    def registro(self) -> Path:
        return SALIDAS / f"{self.nombre}.log"


def _python() -> str:
    venv = RAIZ / ".venv_backend" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
    return str(venv) if venv.exists() else sys.executable


def _partes(trabajadores: int) -> dict[str, Parte]:
    py = _python()
    pnpm = shutil.which("pnpm")  # en Windows es un .cmd: sin shell hay que resolver la ruta completa
    partes = {
        "backend": Parte("backend", [py, "-m", "pytest", "backend/tests", "-n", str(trabajadores), "--dist=worksteal", "-q", "-p", "no:cacheprovider", "--durations=25",
                                       "-m", "not e2e", "--basetemp=.qa/suite/pytest_backend"]),
        "agentes": Parte("agentes", [py, "-m", "pytest", "backend/agents/tests", "-q", "-p", "no:cacheprovider", "--basetemp=.qa/suite/pytest_agentes"]),
    }
    if pnpm:
        partes["web"] = Parte("web", [pnpm, "test"], RAIZ / "frontend")
        partes["pwa"] = Parte("pwa", [pnpm, "test"], RAIZ / "pwa")
        partes["e2e"] = Parte("e2e", [py, "backend/scripts/correr_e2e.py"])  # build de las dos apps y recorridos en un navegador real
    return partes


def _ultima_linea_util(ruta: Path) -> str:
    try:
        lineas = [x.strip() for x in ruta.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
    except OSError:
        return "(sin registro)"
    resumen = [x for x in lineas if " passed" in x or " failed" in x or "Tests " in x or "error" in x.lower()]
    return (resumen or lineas or ["(vacio)"])[-1][:110]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--solo", nargs="+", choices=["backend", "agentes", "web", "pwa", "e2e"], help="correr solo estas partes")
    ap.add_argument("--trabajadores", type=int, default=6, help="procesos de pytest-xdist para el backend (por omision 6; la maquina de referencia tiene 8 hilos)")
    args = ap.parse_args()

    SALIDAS.mkdir(parents=True, exist_ok=True)
    disponibles = _partes(args.trabajadores)
    elegidas = [disponibles[n] for n in (args.solo or list(disponibles)) if n in disponibles]
    faltan = [n for n in (args.solo or ["web", "pwa", "e2e"]) if n not in disponibles]
    if faltan:
        print(f"AVISO: no se encontro pnpm; no se corre {', '.join(faltan)}.")

    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "CI": "1"}  # CI=1: vitest sin modo interactivo ni observador
    t0 = time.perf_counter()
    for p in elegidas:
        salida = p.registro.open("w", encoding="utf-8")
        p.inicio = time.perf_counter()
        p.proceso = subprocess.Popen(p.comando, cwd=p.carpeta, stdout=salida, stderr=subprocess.STDOUT, env=entorno)
        print(f"  lanzada: {p.nombre:8s} -> {p.registro.relative_to(RAIZ)}", flush=True)

    pendientes = list(elegidas)
    while pendientes:
        time.sleep(2)
        for p in list(pendientes):
            if p.proceso.poll() is not None:
                p.fin = time.perf_counter()
                pendientes.remove(p)
                print(f"  terminada: {p.nombre:8s} codigo {p.proceso.returncode} en {p.fin - p.inicio:6.0f} s", flush=True)

    total = time.perf_counter() - t0
    print("\n| parte | codigo | tiempo | resumen |\n|---|---|---|---|")
    for p in elegidas:
        print(f"| {p.nombre} | {p.proceso.returncode} | {p.fin - p.inicio:.0f} s | {_ultima_linea_util(p.registro)} |")
    print(f"\nTiempo de pared: {total:.0f} s ({total / 60:.1f} min)")
    ok = all(p.proceso.returncode == 0 for p in elegidas)
    print("RESULTADO: " + ("TODO EN VERDE" if ok else "HAY FALLOS (ver los registros de .qa/suite/)"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
