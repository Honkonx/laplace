"""
main.py — App FastAPI de Laplace.

Arranque: `uvicorn backend.api.main:app --reload` (correr desde la raíz del repo).

Fase 2 completa (Parte 1: motor + DB: Parte 2: WF-A/WF-A2/WF-B/WF-D/WF-E/WF-F migrados a
Python). El bot de Telegram corre embebido en el ciclo de vida de esta app (polling, no
webhook — más simple para un solo proceso) si `TELEGRAM_BOT_TOKEN` está configurado; si no,
la app arranca igual (útil para tests o para correr solo el gateway de la app/web).
`backend/python/` (n8n + scripts originales) se archivó en `backend/_archive_python/` el
2026-09-10 — nada en `backend/api/` lo invoca (confirmado por grep, ver
`el aviso de archivado de los scripts de Termux` y el registro de decisiones del proyecto); no se borró, solo se movió.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

# `laplace-agents/` (2026-09-10) es un paquete propio en la raíz del repo, separado a propósito
# de `backend/` — el usuario pidió que sea una extensión real, no una carpeta más del backend
# (ver `laplace-agents/README.md`). Sys.path insertion ANTES de importar `routers.scheduler`
# (que hace `import laplace_agents`) — debe correr acá primero para que ese import resuelva.
_LAPLACE_AGENTS_DIR = Path(__file__).resolve().parents[2] / "backend" / "agents"
if str(_LAPLACE_AGENTS_DIR) not in sys.path:
    sys.path.insert(0, str(_LAPLACE_AGENTS_DIR))

# (E402 en los imports de abajo es intencional: dependen del sys.path de laplace-agents de arriba.)
from backend.api.core.config import opciones_de_documentacion, settings, validar_secretos_arranque  # noqa: E402
from backend.api.core.logging_config import configurar_logging  # noqa: E402
from backend.api.core.rate_limit import limiter  # noqa: E402
from backend.api.db.session import SessionLocal  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from backend.api.core.rate_limit import limitar  # noqa: E402

from backend.api.core.errores_validacion import manejador_validacion  # noqa: E402
from backend.api.routers import admin, agent, auth, deportivo, ml_capacidades, ml_modelo, ops, partidos, prediccion_web, resultados, scheduler, seguimientos, simulador, track_record, web, web_catalog  # noqa: E402

log = logging.getLogger("laplace.main")

TZ_CHILE = ZoneInfo("America/Santiago")


# Los trabajos programados viven en `jobs_programados.py` (ING-1); se exponen aquí con los mismos nombres para el ciclo de vida y para las pruebas.
from backend.api.jobs_programados import (  # noqa: E402,F401
    _avisar_verificaciones_atrasadas,
    _job_actualizar_resultados_actuales,
    _job_avisos_favoritos,
    _job_avisos_resultados,
    _job_ciclo_agente,
    _job_colectar_resultados,
    _job_estado_vivo,
    _job_informe_diario,
    _job_informe_semanal,
    _job_laplace_agents,
    _job_latido,
    _job_modelo_laplace,
    _job_purga_datos_viejos,
    _job_reajustar_modelos,
    _job_reentreno_laplace,
    _job_refresco_cuotas,
    _job_reset_jobs_colgados,
    _job_resultados,
    _job_revision_modelo,
    _job_top_picks,
    _job_verificar_fuentes,
    _job_verificar_partidos,
)


def _alertar_creditos_odds(db) -> None:
    """Avisa una vez al día si The Odds API tiene pocos créditos; sin dato (None) no alerta."""
    from backend.api.services.alerting import emitir_alerta
    from backend.api.services.alertas_cuota import debe_alertar_creditos
    from backend.api.services.odds_fetch import consumo_odds_hoy

    restante = consumo_odds_hoy(db).get("restante_api")
    if debe_alertar_creditos(db, restante):
        emitir_alerta("odds_creditos_bajos", {"restante": restante})


async def _recuperar_estado_al_arrancar(app: FastAPI) -> None:
    """Lo que un proceso anterior dejó a medias: análisis en vuelo (H-010), tareas del agente y su conocimiento. Nada de esto tumba el arranque."""
    try:  # H-010: los análisis que quedaron en vuelo de un proceso anterior se cierran y se avisa a quien los pidió
        from backend.api.services import jobs_recuperacion

        with SessionLocal() as db:
            await jobs_recuperacion.recuperar_al_arrancar(db, app.state.http_client)
    except Exception:  # noqa: BLE001
        log.exception("no se pudieron recuperar los trabajos interrumpidos")

    # Sincronización inicial del agente embebido (main.py expone `agent.router` además de
    # `agent_main.py`). Envuelto en try/except para que nunca sea dependencia dura del bot deportivo.
    try:
        from backend.api.services.agent_knowledge import sincronizar_conocimiento_json
        from backend.api.services.task_orchestrator import recuperar_tareas_interrumpidas

        recuperar_tareas_interrumpidas()
        with SessionLocal() as db:
            sincronizar_conocimiento_json(db)
    except Exception:
        log.exception("No se pudo inicializar el estado del agente al arrancar; main.py continúa")


# Esperas (segundos) entre reintentos de arranque del bot; la última se repite sin fin. Prueba larga en Windows (2026-11-20): un ConnectError transitorio justo tras un reinicio dejaba el bot apagado hasta el siguiente reinicio.
ESPERAS_REINTENTO_BOT = (15, 30, 60, 120, 300)


async def _arrancar_bot_telegram(app: FastAPI):
    """El bot de Telegram es una extensión, no una dependencia dura: si no arranca se registra el error y la API sigue. Devuelve la aplicación del bot o None."""
    # Bug real encontrado 2026-09-10 (Telegram inalcanzable en la red real durante una
    # verificación de rutina): si `bot_app.updater.start_polling()` falla (red, DNS, Telegram
    # caído), la excepción se propagaba sin atrapar y el `lifespan` entero fallaba —
    # `ERROR: Application startup failed. Exiting.`, tumbando TODA la API HTTP (web, app,
    # admin, scheduler) por un problema de un componente que debería ser una extensión, no una
    # dependencia dura (mismo principio que ya se verificó para el motor/IA — ver
    # el registro de decisiones del proyecto 2026-09-09/10). Envuelto en try/except: si el bot no puede
    # arrancar, se loguea el error real y la API sigue viva sin el bot — igual que ya pasa
    # cuando falta `TELEGRAM_BOT_TOKEN`.
    bot_app = None
    if settings.TELEGRAM_BOT_TOKEN:
        from backend.api.bot.laplace_bot import construir_app

        try:
            bot_app = construir_app()
            bot_app.bot_data["http_client"] = app.state.http_client
            await bot_app.initialize()
            from backend.api.bot.laplace_bot import registrar_menu

            await registrar_menu(bot_app)
            await bot_app.start()
            await bot_app.updater.start_polling()
        except Exception:
            log.exception(
                "El bot de Telegram no pudo arrancar (red/Telegram inalcanzable) — la API "
                "HTTP sigue corriendo sin el bot y se reintenta en segundo plano"
            )
            with contextlib.suppress(Exception):
                await bot_app.shutdown()  # suelta lo que el intento fallido dejó a medias
            bot_app = None
    else:
        log.warning("TELEGRAM_BOT_TOKEN no configurado — el bot de Telegram no arranca")
    return bot_app


async def _reintentar_bot_telegram(app: FastAPI) -> None:
    """Reintenta el arranque del bot con espera creciente hasta lograrlo; deja el resultado en `app.state.bot_app` para que el cierre lo detenga."""
    intento = 0
    while True:
        await asyncio.sleep(ESPERAS_REINTENTO_BOT[min(intento, len(ESPERAS_REINTENTO_BOT) - 1)])
        intento += 1
        bot_app = await _arrancar_bot_telegram(app)
        if bot_app is not None:
            app.state.bot_app = bot_app
            log.info("El bot de Telegram arrancó en el intento %d", intento + 1)
            return


async def _job_recuperar_perdidos() -> None:
    """Al arrancar, corre una vez los trabajos diarios de hoy que no corrieron por haber encendido tarde (`services/recuperacion_trabajos.py`)."""
    from backend.api.services import recuperacion_trabajos

    funciones = {
        "colector_resultados": _job_colectar_resultados, "refresco_cuotas": _job_refresco_cuotas, "fuentes_deportivas_health": _job_verificar_fuentes,
        "modelo_laplace_sombra": _job_modelo_laplace, "laplace_agents_autoeval": _job_laplace_agents, "wfd_top_picks": _job_top_picks,
    }
    try:
        await recuperacion_trabajos.recuperar(funciones)
    except Exception:  # noqa: BLE001 — la recuperación nunca debe tumbar el arranque
        log.exception("Fallo _job_recuperar_perdidos")


def _registrar_trabajos(ap_scheduler: AsyncIOScheduler) -> None:
    """Los trabajos programados (ids, horarios en hora de Chile): los mismos que antes, en el mismo orden.

    Los de «cada N minutos» y «cada hora» van en UTC a propósito: con `timezone=America/Santiago`, en el fin del horario de verano (la hora de las 23:00 locales se repite)
    APScheduler compara horas locales sin mirar el desfase y el trabajo deja de dispararse cerca de una hora (medido en `test_planificador_reloj_virtual.py`). La cadencia es la
    misma porque los desfases de Chile son horas enteras (−3 y −4)."""
    ap_scheduler.add_job(_job_verificar_fuentes, CronTrigger(hour=7, minute=30, timezone=TZ_CHILE), id="fuentes_deportivas_health")
    ap_scheduler.add_job(_job_actualizar_resultados_actuales, CronTrigger(hour=6, minute=15, timezone=TZ_CHILE), id="resultados_actuales")
    ap_scheduler.add_job(_job_estado_vivo, CronTrigger(hour="6,13", minute=40, timezone=TZ_CHILE), id="estado_vivo_modelo")
    ap_scheduler.add_job(_job_avisos_favoritos, CronTrigger(hour=8, minute=30, timezone=TZ_CHILE), id="avisos_favoritos")
    ap_scheduler.add_job(_job_avisos_resultados, CronTrigger(hour="11,15,19,21", minute=10, timezone=TZ_CHILE), id="avisos_resultados")
    # Auto-evaluación diaria (laplace-agents) — corre ANTES de Top Picks (9am) para que la
    # mayoría de los partidos de liga conocida del día ya estén analizados/cacheados cuando
    # arranca el resto del día. Ver `_job_laplace_agents` arriba.
    ap_scheduler.add_job(_job_laplace_agents, CronTrigger(hour=8, minute=0, timezone=TZ_CHILE), id="laplace_agents_autoeval")
    # Dos pasadas al día: 07:45 y 16:45 (después de que los refrescos de las 07:15 y 15:15 dejaron cargados los partidos de hoy y mañana).
    ap_scheduler.add_job(_job_modelo_laplace, CronTrigger(hour="7,16", minute=45, timezone=TZ_CHILE), id="modelo_laplace_sombra")
    ap_scheduler.add_job(_job_reentreno_laplace, CronTrigger(day_of_week="sun", hour=4, minute=30, timezone=TZ_CHILE), id="modelo_laplace_reentreno")
    ap_scheduler.add_job(_job_top_picks, CronTrigger(hour=9, minute=0, timezone=TZ_CHILE), id="wfd_top_picks")
    ap_scheduler.add_job(_job_resultados, CronTrigger(hour="*/2", minute=0, timezone=TZ_CHILE), id="wfe_resultados_2h")
    ap_scheduler.add_job(_job_resultados, CronTrigger(hour=7, minute=0, timezone=TZ_CHILE), id="wfe_resultados_7am")
    # Verificación por hora de partido (AU-2): cada 10 min, y 45 s después de arrancar para recuperar lo vencido con el backend apagado.
    ap_scheduler.add_job(_job_verificar_partidos, CronTrigger(minute="*/10", timezone=timezone.utc), id="verificar_partidos")
    ap_scheduler.add_job(_job_informe_semanal, CronTrigger(day_of_week="sun", hour=21, minute=30, timezone=TZ_CHILE), id="informe_semanal")
    # Evaluación de fin de día (AUT-14): 21:30 el de hoy (antes de la parada de las 22:00 de un día de prueba) y 09:30 el de ayer, ya con los partidos nocturnos cerrados.
    ap_scheduler.add_job(_job_informe_diario, CronTrigger(hour=21, minute=30, timezone=TZ_CHILE), kwargs={"dias_atras": 0}, id="informe_diario")
    ap_scheduler.add_job(_job_informe_diario, CronTrigger(hour=9, minute=30, timezone=TZ_CHILE), kwargs={"dias_atras": 1}, id="informe_diario_ayer")
    if settings.AGENTE_CICLO_ACTIVO:
        ap_scheduler.add_job(_job_ciclo_agente, CronTrigger(minute="*/30", timezone=timezone.utc), id="ciclo_agente")
        ap_scheduler.add_job(_job_ciclo_agente, "date", run_date=datetime.now(TZ_CHILE) + timedelta(seconds=150), id="ciclo_agente_arranque")
    # Recupera lo de hoy que no corrió por haber encendido tarde (AUT-7); 60 s después de arrancar, con el modo automático activo.
    ap_scheduler.add_job(_job_recuperar_perdidos, "date", run_date=datetime.now(TZ_CHILE) + timedelta(seconds=60), id="recuperacion_arranque")
    ap_scheduler.add_job(_job_latido, CronTrigger(minute="*", timezone=timezone.utc), id="ops_latido")
    ap_scheduler.add_job(_job_revision_modelo, CronTrigger(minute=5, timezone=timezone.utc), id="ops_revision_modelo")
    ap_scheduler.add_job(_job_revision_modelo, "date", run_date=datetime.now(TZ_CHILE) + timedelta(seconds=90), id="ops_revision_modelo_arranque")
    ap_scheduler.add_job(_job_verificar_partidos, "date", run_date=datetime.now(TZ_CHILE) + timedelta(seconds=45), id="verificar_partidos_arranque")
    # Refresco de cuotas/tablas de hoy y mañana, con tope diario de peticiones (ver
    # `_job_refresco_cuotas`). Dos pasadas al día: antes de Top Picks/auto-evaluación no hace falta
    # (la caché de liga dura 2h), por eso 07:15 y 15:15 y no más — el tope protege la cuota mensual.
    ap_scheduler.add_job(_job_refresco_cuotas, CronTrigger(hour="7,15", minute=15, timezone=TZ_CHILE), id="refresco_cuotas")
    # Colector diario de resultados (ver `_job_colectar_resultados`): 02:30 captura la jornada completa
    # de ayer (incluida la de América) y 12:30 la de la mañana en Asia/Europa; no choca con los demás.
    ap_scheduler.add_job(_job_colectar_resultados, CronTrigger(hour="2,12", minute=30, timezone=TZ_CHILE), id="colector_resultados")
    # Reajuste semanal de modelos con la capa de resultados en vivo (domingo de madrugada, hora
    # Chile, cuando casi no hay partidos ni tráfico). Ver `_job_reajustar_modelos`.
    ap_scheduler.add_job(_job_reajustar_modelos, CronTrigger(day_of_week="sun", hour=3, minute=30, timezone=TZ_CHILE), id="reajuste_modelos")
    # Mantenimiento: recupera jobs huérfanos colgados en 'procesando' — ver
    # `_job_reset_jobs_colgados` arriba (hallazgo real de la auditoría 2026-09-09).
    ap_scheduler.add_job(_job_reset_jobs_colgados, CronTrigger(minute="*/15", timezone=timezone.utc), id="mantenimiento_jobs_colgados")
    # Purga de datos viejos (partidos_dia > 90 días + stats_cache expirado) — ver
    # `_job_purga_datos_viejos` arriba (hallazgo real de la auditoría 2026-09-09). Corre a las
    # 4am hora Chile, madrugada de baja actividad.
    ap_scheduler.add_job(_job_purga_datos_viejos, CronTrigger(hour=4, minute=0, timezone=TZ_CHILE), id="purga_datos_viejos")


def _crear_planificador() -> AsyncIOScheduler:
    """Planificador con tolerancia a corridas perdidas, los trabajos registrados, la compuerta del modo automático y ya iniciado."""
    # APScheduler reemplaza los cron triggers de n8n (WF-D 9AM Chile, WF-E cada 2h + 07:00) —
    # antes solo invocables a mano vía routers/scheduler.py; ahora corren automáticos, igual
    # que en producción hoy con n8n.
    # Tolerancia a corridas perdidas (reinicio, suspensión de la máquina): una hora de gracia y, si se acumularon varias, una sola (`coalesce`); nunca dos a la vez.
    ap_scheduler = AsyncIOScheduler(timezone=TZ_CHILE, job_defaults={"misfire_grace_time": 3600, "coalesce": True, "max_instances": 1})
    _registrar_trabajos(ap_scheduler)
    # Interruptor maestro (modo automático): con el modo en pausa los trabajos que producen o gastan algo no hacen nada; la vigilancia sigue (`services/modo_automatico.py`).
    from backend.api.services import modo_automatico

    log.info("modo automático: %d trabajos con puerta", modo_automatico.instalar_compuerta(ap_scheduler))
    ap_scheduler.start()
    return ap_scheduler


async def _detener(app: FastAPI, ap_scheduler: AsyncIOScheduler, bot_app) -> None:
    ap_scheduler.shutdown(wait=False)
    tarea = getattr(app.state, "tarea_reintento_bot", None)
    if tarea is not None:
        tarea.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await tarea
    bot_app = bot_app or getattr(app.state, "bot_app", None)
    if bot_app is not None:
        await bot_app.updater.stop()
        await bot_app.stop()
        await bot_app.shutdown()
    await app.state.http_client.aclose()


@asynccontextmanager
async def lifespan(app: FastAPI):
    configurar_logging()
    validar_secretos_arranque(settings)
    from backend.api.core.esquema import asegurar_esquema

    asegurar_esquema()  # incidente 2026-11-11: código nuevo contra una base sin migrar
    app.state.http_client = httpx.AsyncClient()
    await _recuperar_estado_al_arrancar(app)
    bot_app = await _arrancar_bot_telegram(app)
    if bot_app is None and settings.TELEGRAM_BOT_TOKEN:
        app.state.tarea_reintento_bot = asyncio.create_task(_reintentar_bot_telegram(app))
    ap_scheduler = _crear_planificador()
    # Expuesto en app.state para que GET /api/v1/scheduler/status pueda confirmar en vivo si sigue corriendo (healthcheck real, ver routers/scheduler.py).
    app.state.ap_scheduler = ap_scheduler
    try:
        yield
    finally:
        await _detener(app, ap_scheduler, bot_app)


app = FastAPI(
    title="Laplace API",
    description="Motor de predicciones deportivas + bot Telegram + gateway app — backend FastAPI",
    version="0.4.0",
    lifespan=lifespan,
    **opciones_de_documentacion(),
)

# Rate limiting (slowapi) — ver backend/api/core/rate_limit.py para el límite elegido y por
# qué. `app.state.limiter` + el exception handler son el wiring que pide slowapi para que
# `RateLimitExceeded` se traduzca a un 429 real en vez de propagar como error 500.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_exception_handler(RequestValidationError, manejador_validacion)  # un cuerpo con NaN daba 500 en vez de 422

# CORS — sin este middleware, un navegador bloquea cualquier llamada de `frontend/` (Astro)
# a esta API si algún endpoint se llega a llamar directo desde el cliente. Origen(es)
# permitidos vía `CORS_ORIGINS` (backend/api/core/config.py) — si está vacío (default), no
# se agrega el middleware y el comportamiento por default de FastAPI/Starlette (sin headers
# CORS) queda como está: restrictivo, ningún origen cross-site puede leer la respuesta.
if settings.cors_origins_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        # Sin esto el navegador no puede leer `Retry-After` de un 429 y la interfaz no sabe cuánto esperar.
        expose_headers=["Retry-After", "X-RateLimit-Remaining"],
    )

app.include_router(deportivo.router)
app.include_router(ml_modelo.router)
app.include_router(ml_capacidades.router)
app.include_router(partidos.router)
app.include_router(resultados.router)
app.include_router(scheduler.router)
app.include_router(auth.router)
app.include_router(simulador.router)
app.include_router(web.router)
app.include_router(prediccion_web.router)
app.include_router(admin.router)
app.include_router(track_record.router)
app.include_router(agent.router)
app.include_router(seguimientos.router)
app.include_router(ops.router)
app.include_router(web_catalog.router)

# El gateway de la app Android (`POST /api/v1/deportivo` y el alias `POST /webhook/kairos-app`) se archivó en `__archivado/backend-app/` (plan D, PEND-9, DT-010).


def _estado_verificacion() -> dict:
    """Cola de verificación por estado y cuántas llevan más de 90 min vencidas; nunca rompe el healthcheck (sin tabla → `disponible: false`)."""
    try:
        from backend.api.services import verificacion

        with SessionLocal() as db:
            return {"disponible": True, **verificacion.estado_cola(db)}
    except Exception as exc:  # noqa: BLE001
        log.debug("_estado_verificacion: error ignorado a propósito (el flujo sigue)", exc_info=True)
        return {"disponible": False, "motivo": type(exc).__name__}


PLAZO_HEALTH_S = 10.0
_cache_health: dict = {"hasta": 0.0, "valor": None}


def limpiar_cache_health() -> None:
    _cache_health.update(hasta=0.0, valor=None)


def _partes_caras_de_health(reloj=time.monotonic) -> tuple[dict, dict]:
    """(cola de verificación, estado del esquema). Cada una abre la base y la segunda lee las migraciones con Alembic (y deja líneas INFO en el registro): se calculan como mucho una vez cada
    `PLAZO_HEALTH_S` segundos, no en cada llamada (DT-8). Un cambio de esquema se ve pasado el plazo."""
    ahora = reloj()
    if _cache_health["valor"] is None or ahora >= _cache_health["hasta"]:
        from backend.api.core import esquema as _esquema

        _cache_health.update(valor=(_estado_verificacion(), _esquema.estado_esquema()), hasta=ahora + PLAZO_HEALTH_S)
    return _cache_health["valor"]


@app.get("/health")
@limitar("120/minute")   # público y con trabajo por llamada (base, esquema y cola): sin límite servía para cargar el servidor (SEC-1); un monitor lo consulta mucho menos
def health(request: Request) -> dict:
    """Healthcheck mínimo del backend deportivo, independiente de Telegram y del agente."""
    from backend.api.services import consenso as _consenso

    verificacion, esquema = _partes_caras_de_health()
    from backend.api.core import version_commit as _version_commit

    return {"status": "ok", "component": "sports-bot", "version": app.version, "commit": _version_commit.commit_corto(), "verificacion": verificacion,
            "consenso": {"contrato": _consenso.CONTRATO_CONSENSO, "pesos": dict(_consenso.PESOS_BASE)}, "esquema": esquema}  # MB-44: el agente registra esto como estado de la pieza «bot»


@app.get("/api/v1/health")
def health_v1() -> dict:
    return {"status": "ok"}


@app.get("/capabilities")
def capabilities() -> dict:
    return {"component": "sports-bot", "independent": True, "capabilities": ["football", "fixtures", "predictions", "odds", "results", "top-picks", "telegram-sports"], "optional_extensions": ["agent"]}


@app.get("/dependencies/agent")
@limitar("30/minute")
async def agent_dependency(request: Request) -> dict:
    """Detecta el agente sin convertirlo en requisito del bot deportivo."""
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.get(f"{settings.AGENT_URL.rstrip('/')}/capabilities")
            response.raise_for_status()
            return {"available": True, "capabilities": response.json()}   # sin la URL interna: la ruta no pide sesión
    except Exception as exc:
        log.debug("agent_dependency: error ignorado a propósito (el flujo sigue)", exc_info=True)
        return {"available": False, "reason": type(exc).__name__}


# La web compilada (frontend/dist), si existe, se entrega desde este mismo puerto: instalación portable sin Node.
from backend.api.web_estatico import montar_pagina_sin_web, montar_web  # noqa: E402

if not montar_web(app, settings.repo_root):
    montar_pagina_sin_web(app)
