"""Servidor estático de la SPA `pwa/`, independiente de la web canónica."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from backend.api.core.config import settings

app = FastAPI(title="Laplace PWA estática", docs_url=None, redoc_url=None, openapi_url=None)

_BASE = (settings.repo_root / "pwa" / "dist").resolve()
_SIN_CACHE = {"index.html", "sw.js", "manifest.json", "registerSW.js"}
_CACHE_LARGO = {"Cache-Control": "public, max-age=31536000, immutable"}


def _respuesta(ruta: str) -> FileResponse:
    candidato = (_BASE / ruta).resolve() if ruta else _BASE / "index.html"
    if candidato != _BASE and _BASE not in candidato.parents:
        raise HTTPException(status_code=404, detail="Archivo no encontrado")
    if candidato.is_file():
        nombre = candidato.relative_to(_BASE).as_posix()
        if nombre.startswith("assets/"):
            headers = _CACHE_LARGO
        elif nombre in _SIN_CACHE or nombre.endswith(".html"):
            headers = {"Cache-Control": "no-cache"}
        else:
            headers = {"Cache-Control": "public, max-age=3600"}
        return FileResponse(candidato, headers=headers)
    if Path(ruta).suffix:
        raise HTTPException(status_code=404, detail="Archivo no encontrado")
    index = _BASE / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=503, detail="PWA sin compilar")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})


@app.get("/health")
def health() -> dict[str, str]:
    if not (_BASE / "index.html").is_file():
        raise HTTPException(status_code=503, detail="PWA sin compilar")
    return {"status": "ok", "component": "pwa-static"}


@app.get("/{ruta:path}")
def servir(ruta: str = "") -> FileResponse:
    return _respuesta(ruta)
