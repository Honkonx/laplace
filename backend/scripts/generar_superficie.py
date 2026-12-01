"""Superficie de rutas del backend y del agente: método, ruta y cómo se protege cada una (plan A, SEC-1).

Uso:  python backend/scripts/generar_superficie.py            escribe backend/tests/superficie_publica.json
      python backend/scripts/generar_superficie.py --listar   solo imprime las rutas públicas

El archivo JSON lo vigila `backend/tests/test_superficie_publica.py`: una ruta nueva, una que cambia de tipo o una pública sin justificar en
`docs/backend/SUPERFICIE_PUBLICA.md` hace fallar la prueba. Así una ruta pública no aparece por descuido (dos hallazgos de seguridad del mismo endpoint, 2026-11-18).

Tipos: `admin` (rol administrador), `sesion` (JWT), `sesion_con_plan` (JWT y plan pro, max o administrador, comprobados dentro del handler),
`publica_con_sesion_opcional` (pública, pero muestra más con sesión), `clave_de_la_app` (header `x-kairos-key`, solo la app archivada),
`clave_interna_ml` (header `x-laplace-ml-key`, para llamadores de confianza del modelo), `publica` (sin autenticación) y `estatica` (la web compilada).
No se modifica nada ni se toca ninguna base: se importa la aplicación con una base en memoria.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

# Importar la aplicación no debe tocar la base real ni arrancar nada: base en memoria y coordinador apagado (igual que conftest.py).
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["OPS_COORDINADOR"] = "false"

RUTA_JSON = RAIZ / "backend" / "tests" / "superficie_publica.json"
TIPOS_PUBLICOS = ("publica", "publica_con_sesion_opcional")

# Rutas que se protegen por dentro (sin `Depends`): se declaran aquí tras leer el código de cada una.
AUTENTICACION_INTERNA: dict[tuple[str, str], str] = {
    ("GET", "/api/v1/simulador/{liga_slug}"): "sesion_con_plan",   # `routers/simulador.py`: exige sesión y plan pro, max o administrador dentro del handler (reglas de simulaciones)
}


def _nombres(dependant) -> tuple[set[str], set[str]]:
    llamadas: set[str] = set()
    cabeceras: set[str] = set()

    def recorrer(d) -> None:
        for h in d.header_params:
            cabeceras.add((h.alias or h.name).lower())
        for sub in d.dependencies:
            if sub.call is not None:
                llamadas.add(getattr(sub.call, "__name__", str(sub.call)))
            recorrer(sub)

    recorrer(dependant)
    return llamadas, cabeceras


def _tipo(ruta, metodo: str, servicio: str) -> str:
    llamadas, cabeceras = _nombres(ruta.dependant)
    if "requerir_admin" in llamadas:
        return "admin"
    if "obtener_usuario_actual" in llamadas:
        return "sesion"
    if "obtener_usuario_opcional" in llamadas:
        return "publica_con_sesion_opcional"
    if "x-kairos-key" in cabeceras:
        return "clave_de_la_app"
    if "x-laplace-ml-key" in cabeceras:
        return "clave_interna_ml"
    return AUTENTICACION_INTERNA.get((metodo, ruta.path), "publica")


def _limite(ruta) -> str:
    """El límite de peticiones declarado con `@limitar(...)` ('60 per 1 minute') o '' si no tiene."""
    from backend.api.core.rate_limit import limiter

    limites = limiter._route_limits.get(f"{ruta.endpoint.__module__}.{ruta.endpoint.__name__}") or []  # noqa: SLF001
    return ", ".join(str(x.limit) for x in limites)


def calcular() -> list[dict]:
    from fastapi.routing import APIRoute
    from starlette.routing import Mount

    from backend.api import agent_main, main

    filas: list[dict] = []
    for servicio, app in (("backend", main.app), ("agente", agent_main.app)):
        for r in app.routes:
            if isinstance(r, APIRoute) and r.path == "/" and getattr(r.endpoint, "__name__", "") == "_raiz_sin_web":
                continue   # la raíz sin `frontend/dist` es una página fija que explica cómo agregar la web, no una ruta de la API: no se cuenta para que el resultado no dependa de si la web está compilada (un clon limpio no la trae)
            if isinstance(r, APIRoute):
                for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
                    filas.append({"servicio": servicio, "metodo": m, "ruta": r.path, "tipo": _tipo(r, m, servicio), "limite": _limite(r)})
            elif isinstance(r, Mount):
                filas.append({"servicio": servicio, "metodo": "GET", "ruta": (r.path or "/") + "*", "tipo": "estatica", "limite": ""})
    return sorted(filas, key=lambda f: (f["servicio"], f["ruta"], f["metodo"]))


def main_cli() -> int:
    filas = calcular()
    if "--listar" in sys.argv:
        for f in filas:
            if f["tipo"] in TIPOS_PUBLICOS:
                print(f"{f['servicio']:8} {f['metodo']:6} {f['ruta']:45} [{f['tipo']}] límite: {f['limite'] or 'NINGUNO'}")
        return 0
    cuenta: dict[str, int] = {}
    for f in filas:
        cuenta[f["tipo"]] = cuenta.get(f["tipo"], 0) + 1
    RUTA_JSON.write_text(json.dumps({"rutas": filas}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(filas)} rutas escritas en {RUTA_JSON.relative_to(RAIZ)}: {cuenta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
