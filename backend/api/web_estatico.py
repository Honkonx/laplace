"""web_estatico.py — sirve la web compilada (`frontend/dist`) desde el propio backend, en el mismo puerto.

Por qué: en la instalación portable no hay Node. El instalador (o el empaquetador) deja `frontend/dist` compilado y el backend lo
entrega, de modo que `http://127.0.0.1:9001/` abre la web y la API vive en el mismo origen (sin CORS ni dirección de API que
configurar). En desarrollo se sigue usando `pnpm dev` (puerto 9002) y esto no hace nada si no existe `frontend/dist/index.html`.

Cómo: no agrega una ruta comodín (que convertiría un POST a una ruta inexistente en 405); intercepta el 404 de un GET que no es de
la API y entrega el archivo estático o, si es una ruta de la SPA (/historial, /agente…), el `index.html`.

Reglas (`deploy-safety.md`, sección Service Worker): `index.html`, `sw.js` y `manifest.json` nunca se cachean (`no-cache`) para que
nadie quede pegado a una versión vieja; los archivos con hash en `assets/` sí, por un año. Las rutas de la API (`/api/...`,
`/health`, `/docs`, `/openapi.json`…) nunca caen en el `index.html`: un 404 de la API sigue siendo un 404 en JSON.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse, HTMLResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

PREFIJOS_RESERVADOS = ("api/", "health", "docs", "redoc", "openapi.json", "webhook/", "capabilities", "dependencies/")
SIN_CACHE = {"Cache-Control": "no-cache"}
CACHE_LARGO = {"Cache-Control": "public, max-age=31536000, immutable"}
ARCHIVOS_SIN_CACHE = {"index.html", "sw.js", "manifest.json", "registerSW.js"}

PAGINA_SIN_WEB = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Laplace está encendido</title>
<style>
  :root { --fondo: #f6f7f9; --tarjeta: #ffffff; --texto: #1d2330; --suave: #5d6678; --acento: #1f6feb; --borde: #dfe3ea; --codigo: #eef1f6; }
  @media (prefers-color-scheme: dark) { :root { --fondo: #12151c; --tarjeta: #1a1f29; --texto: #e8ebf2; --suave: #99a3b6; --acento: #6aa5ff; --borde: #2b3240; --codigo: #232a37; } }
  body { margin: 0; font: 16px/1.5 system-ui, sans-serif; background: var(--fondo); color: var(--texto); }
  main { max-width: 38rem; margin: 0 auto; padding: 2.5rem 1rem; }
  section { background: var(--tarjeta); border: 1px solid var(--borde); border-radius: 12px; padding: 1.25rem 1.5rem; }
  h1 { font-size: 1.4rem; margin: 0 0 .25rem; }
  p { margin: .5rem 0; color: var(--suave); }
  code { background: var(--codigo); border-radius: 6px; padding: .1rem .4rem; color: var(--texto); }
  a { color: var(--acento); }
  ul { padding-left: 1.2rem; color: var(--suave); }
</style>
</head>
<body>
<main>
  <section>
    <h1>Laplace está encendido</h1>
    <p>El backend, el bot de Telegram y el agente funcionan. Esta instalación no incluye la web.</p>
    <p>Para agregarla (descarga Node y la compila):</p>
    <ul>
      <li>Windows: <code>instalar.bat -ConWeb</code></li>
      <li>Linux, macOS y WSL: <code>./instalar.sh --con-web</code></li>
    </ul>
    <p>Después apaga y enciende: <code>laplace detener</code> y <code>laplace iniciar</code>. Estado del backend: <a href="/health">/health</a>.</p>
  </section>
</main>
</body>
</html>
"""


def directorio_web(raiz: Path) -> Path | None:
    dist = raiz / "frontend" / "dist"
    return dist if (dist / "index.html").is_file() else None


def _cabeceras(ruta_relativa: str) -> dict[str, str]:
    if ruta_relativa.startswith("assets/"):
        return CACHE_LARGO
    if ruta_relativa in ARCHIVOS_SIN_CACHE or ruta_relativa.endswith(".html"):
        return SIN_CACHE
    return {"Cache-Control": "public, max-age=3600"}


def _es_reservada(ruta: str) -> bool:
    return any(ruta == p.rstrip("/") or ruta.startswith(p) for p in PREFIJOS_RESERVADOS)


def respuesta_web(base: Path, ruta: str) -> Response | None:
    """Archivo estático, `index.html` para una ruta de la SPA, o None si no corresponde a la web (404 real)."""
    if _es_reservada(ruta):
        return None
    candidato = (base / ruta).resolve() if ruta else base / "index.html"
    # Nunca salir de `frontend/dist` (../ o rutas absolutas).
    if candidato != base and base not in candidato.parents:
        return None
    if candidato.is_file():
        return FileResponse(candidato, headers=_cabeceras(candidato.relative_to(base).as_posix()))
    if Path(ruta).suffix:  # un archivo con extensión que no existe es un 404, no una ruta de la SPA
        return None
    return FileResponse(base / "index.html", headers=SIN_CACHE)


def montar_web(app: FastAPI, raiz: Path) -> bool:
    """Devuelve False (y no cambia nada) si no hay `frontend/dist/index.html`."""
    dist = directorio_web(raiz)
    if dist is None:
        return False
    base = dist.resolve()

    @app.exception_handler(StarletteHTTPException)
    async def _manejar_404(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404 and request.method == "GET":
            respuesta = respuesta_web(base, request.url.path.lstrip("/"))
            if respuesta is not None:
                return respuesta
        return await http_exception_handler(request, exc)

    return True


def montar_pagina_sin_web(app: FastAPI) -> None:
    """Sin `frontend/dist` la raíz no debe ser un 404 en JSON: dice que Laplace está encendido y cómo agregar la web (`instalar --con-web`).
    Solo cubre `/`; el resto de rutas inexistentes sigue siendo un 404 de la API."""

    @app.get("/", include_in_schema=False)
    def _raiz_sin_web() -> HTMLResponse:
        return HTMLResponse(PAGINA_SIN_WEB, headers=SIN_CACHE)
