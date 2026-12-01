"""core/version_commit.py — qué commit corre de verdad en esta instalación.

Una copia de prueba o instalada no trae `.git`: el commit llega en un archivo `commit.txt` que escribe quien copia el código (los scripts de copia de las instalaciones de prueba), o en la
variable `LAPLACE_COMMIT`. En un clon de desarrollo se lee de `git`. Sirve para comprobar que lo que corre es lo que está en el repositorio (`multi-machine-continuity.md`: un `/health` en
200 no prueba que el código nuevo esté cargado). Orden: variable de entorno, `commit.txt`, `git`, «desconocido». Nunca falla.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
_VALIDO = re.compile(r"^[0-9a-fA-F]{7,40}(\+sucio)?$")
DESCONOCIDO = "desconocido"
_GIT: dict[Path, str] = {}   # `git` se consulta una vez por proceso: el commit no cambia mientras corre y `/health` se llama muy seguido


def _limpio(texto: str | None) -> str | None:
    valor = (texto or "").strip().splitlines()[0].strip() if (texto or "").strip() else ""
    return valor[:48] if _VALIDO.match(valor) else None


def commit_corto(raiz: Path | None = None) -> str:
    raiz = raiz or RAIZ
    desde_entorno = _limpio(os.environ.get("LAPLACE_COMMIT"))
    if desde_entorno:
        return desde_entorno
    archivo = raiz / "commit.txt"
    try:
        if archivo.is_file():
            leido = _limpio(archivo.read_text(encoding="utf-8", errors="replace"))
            if leido:
                return leido
    except OSError:
        pass
    if (raiz / ".git").exists():
        if raiz not in _GIT:
            try:
                salida = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=raiz, capture_output=True, text=True, timeout=3, check=False)  # noqa: S603, S607
                _GIT[raiz] = _limpio(salida.stdout) or DESCONOCIDO
            except (OSError, subprocess.SubprocessError):
                _GIT[raiz] = DESCONOCIDO
        return _GIT[raiz]
    return DESCONOCIDO
