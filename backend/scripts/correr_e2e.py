"""Construye la web y la PWA y corre los recorridos de punta a punta en un navegador real (Edge sin ventana, Playwright).

Uso (desde la raiz del repositorio):
    python backend/scripts/correr_e2e.py            # build de frontend/ y pwa/, luego los recorridos
    python backend/scripts/correr_e2e.py --sin-build  # usa los dist que ya existen

Los recorridos viven en `backend/tests/e2e/` (marca `e2e`) y se omiten con motivo si falta el build, Playwright o Edge. Necesita `pnpm` (nunca npm) y `pip install -r backend/requirements-dev.txt`."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _python() -> str:
    venv = RAIZ / ".venv_backend" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
    return str(venv) if venv.exists() else sys.executable


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sin-build", action="store_true", help="no reconstruir frontend/ y pwa/ (usa su dist actual)")
    args = ap.parse_args()
    if not args.sin_build:
        pnpm = shutil.which("pnpm")
        if not pnpm:
            print("Falta pnpm: instala pnpm (npm y npx estan prohibidos) o usa --sin-build con un dist ya hecho.")
            return 2
        for carpeta in ("frontend", "pwa"):
            print(f"-- build de {carpeta}/", flush=True)
            if subprocess.run([pnpm, "build"], cwd=RAIZ / carpeta).returncode != 0:
                print(f"El build de {carpeta}/ fallo: no se corren los recorridos con un dist viejo.")
                return 1
    comando = [_python(), "-m", "pytest", "backend/tests/e2e", "-m", "e2e", "-q", "-p", "no:cacheprovider", "--basetemp=.qa/suite/pytest_e2e", "-rs"]
    return subprocess.run(comando, cwd=RAIZ, env={**os.environ, "PYTHONIOENCODING": "utf-8"}).returncode


if __name__ == "__main__":
    raise SystemExit(main())
