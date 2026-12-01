"""Entrada independiente del agente superior de Laplace.

Este proceso no inicia Telegram, scheduler ni workers deportivos. Puede funcionar aunque el
bot deportivo esté detenido y descubre sus capacidades mediante el endpoint de salud.
"""
from __future__ import annotations

import asyncio

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging

from backend.api.core.config import opciones_de_documentacion, settings
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from backend.api.core.errores_validacion import manejador_validacion
from backend.api.core.rate_limit import limiter, limitar
from backend.api.routers import agent, seguimientos
from backend.api.db.session import SessionLocal
from backend.api.services.agent_knowledge import sincronizar_conocimiento_json
from backend.api.services.task_orchestrator import recuperar_tareas_interrumpidas, reencolar_tareas_pendientes

log = logging.getLogger("laplace.agent_main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from backend.api.core.esquema import asegurar_esquema

    asegurar_esquema()
    recuperar_tareas_interrumpidas()
    try:
        with SessionLocal() as db:
            sincronizar_conocimiento_json(db)
    except Exception:
        log.exception("No se pudo sincronizar el conocimiento al arrancar; el agente continúa")
    if settings.AGENT_LOCAL_EXECUTOR:
        reencolar_tareas_pendientes()
    bot_app = None
    if settings.AGENT_TELEGRAM_BOT_TOKEN:
        from backend.api.bot.laplace_agent_bot import construir_app
        try:
            bot_app = construir_app()
            await bot_app.initialize()
            await bot_app.start()
            await bot_app.updater.start_polling()
        except Exception:
            log.exception("El bot Telegram del agente no pudo arrancar; la API del agente continúa disponible")
            bot_app = None
    coordinador = None
    if settings.OPS_COORDINADOR:
        from backend.api.services import ops_coordinador

        coordinador = asyncio.create_task(ops_coordinador.bucle(), name="ops_coordinador")
    yield
    if coordinador is not None:
        coordinador.cancel()
    if bot_app is not None:
        await bot_app.updater.stop()
        await bot_app.stop()
        await bot_app.shutdown()

app = FastAPI(title="Laplace Agent", description="Agente superior universal de Laplace", version="0.1.0", lifespan=lifespan, **opciones_de_documentacion())
if settings.cors_origins_list:
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_exception_handler(RequestValidationError, manejador_validacion)
app.state.limiter = limiter                                                    # los límites de peticiones de las rutas públicas (SEC-1)
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.include_router(agent.router)
app.include_router(seguimientos.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "component": "agent", "version": app.version}


@app.get("/capabilities")
def capabilities() -> dict:
    return {"component": "agent", "independent": True, "capabilities": ["chat", "memory", "knowledge", "runs", "tasks", "subagents", "sports-tools", "admin-routing"], "optional_extensions": ["sports-bot"]}


@app.get("/dependencies/sports")
@limitar("30/minute")
async def sports_dependency(request: Request) -> dict:
    url = settings.SPORTS_BACKEND_URL.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.get(f"{url}/capabilities")
            response.raise_for_status()
            return {"available": True, "capabilities": response.json()}   # sin la URL interna: la ruta no pide sesión
    except Exception as exc:
        log.debug("sports_dependency: error ignorado a propósito (el flujo sigue)", exc_info=True)
        return {"available": False, "reason": type(exc).__name__}
