"""backend/api/jobs_programados.py — las funciones de los trabajos programados del backend (plan A, ING-1).

Antes vivían en `main.py`, que llegó a 764 líneas. Se movieron sin cambiar su comportamiento; `main.py` las vuelve a exponer con los mismos nombres (`main._job_resultados`, etc.)
y su ciclo de vida las programa igual que antes (qué trabajo corre y cuándo sigue en `main.lifespan`).

Dos nombres se resuelven en `main` AL LLAMAR, no al importar: `SessionLocal` y `_alertar_creditos_odds`. Las pruebas los parchean ahí (`monkeypatch.setattr(main, "SessionLocal", …)`)
y así el parche sigue valiendo para estas funciones.
"""
from __future__ import annotations

import asyncio
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

# `backend/agents/` (laplace_agents) se importa dentro de `_job_laplace_agents`: el mismo ajuste de sys.path que hace `main.py`.
_LAPLACE_AGENTS_DIR = Path(__file__).resolve().parents[2] / "backend" / "agents"
if str(_LAPLACE_AGENTS_DIR) not in sys.path:
    sys.path.insert(0, str(_LAPLACE_AGENTS_DIR))

from backend.api.core.config import settings  # noqa: E402

log = logging.getLogger("laplace.main")   # el mismo registro que antes: nada cambia para quien filtra por nombre

TZ_CHILE = ZoneInfo("America/Santiago")


def SessionLocal():  # noqa: N802 — se llama igual que en main para que el código movido no cambie
    """Abre una sesión con el `SessionLocal` de `main` (el que parchean las pruebas)."""
    from backend.api import main

    return main.SessionLocal()


def _alertar_creditos_odds(db) -> None:
    """Delega en `main._alertar_creditos_odds` (donde las pruebas la parchean)."""
    from backend.api import main

    main._alertar_creditos_odds(db)


async def _job_top_picks() -> None:
    """Calcula y publica el informe diario de Top Picks en el canal.

    Reemplaza el cron 9AM Chile de WF-D y publica el informe diario.

    Solo los picks que pasan el umbral estadístico llegan al canal. Si ningún partido lo pasa,
    el canal recibe el informe de transparencia correspondiente, nunca un pick inventado.

    2026-09-09 — registra cada corrida en `scheduler_runs` (ver `db/scheduler_repo.py` y
    `GET /api/v1/scheduler/status`), para poder confirmar que el cron sigue vivo sin ir a
    revisar logs a mano."""
    from backend.api.db import scheduler_repo
    from backend.api.routers.scheduler import JOB_TOP_PICKS

    # Bug real encontrado 2026-09-09 (mientras se testeaba `_job_laplace_agents`, que copiaba
    # este mismo patrón): `async with httpx.AsyncClient() as client, SessionLocal() as db:`
    # combina un context manager ASYNC con uno SÍNCRONO en un solo `async with` — Python exige
    # que TODOS los items de un `async with a, b:` soporten `__aenter__`/`__aexit__`, y
    # `Session` (SQLAlchemy síncrono) no lo soporta (`TypeError: 'Session' object does not
    # support the asynchronous context manager protocol`, confirmado con un test real). Esto
    # significa que el cron automático de Top Picks (9am Chile) tiraba esa excepción en CADA
    # disparo desde que existe este código — nunca llegó a ejecutar nada real. Los disparos
    # MANUALES (`routers/scheduler.py`) nunca tuvieron este bug porque reciben `db` vía
    # `Depends(get_db)`, un camino totalmente distinto. Fix: `with SessionLocal() as db:`
    # (síncrono) anidado DENTRO del `async with` del cliente HTTP, nunca combinados en la
    # misma sentencia.
    async with httpx.AsyncClient() as client:
        from backend.api.services import top_picks

        with SessionLocal() as db:
            try:
                resultado = await top_picks.generar_top_picks_dia(db, client)
                publicado = await top_picks.publicar_top_picks(db, client, resultado)
                detalle = "publicado" if publicado else "ya_publicado_o_error_telegram"
                if resultado.get("sin_candidatos"):
                    detalle = f"sin_candidatos:{detalle}"
                elif resultado.get("sin_picks_validos"):
                    detalle = f"sin_picks_validos:{detalle}"
                scheduler_repo.registrar_run(db, JOB_TOP_PICKS, ok=publicado, detalle=detalle)
            except Exception:
                log.exception("Fallo _job_top_picks")
                scheduler_repo.registrar_run(db, JOB_TOP_PICKS, ok=False)
                raise


async def _job_resultados() -> None:
    """Verifica los resultados finales y califica los pronósticos pendientes y las observaciones del laboratorio.

    Reemplaza el cron cada 2h + 07:00 de WF-E. Registra cada corrida en `scheduler_runs`
    (ver docstring de `_job_top_picks`) — WF-E corre bajo dos ids de cron (`wfe_resultados_2h`/
    `wfe_resultados_7am`) que comparten la misma lógica, así que ambos se registran bajo el
    mismo `job_name` lógico (`JOB_RESULTADOS`)."""
    from backend.api.db import scheduler_repo
    from backend.api.routers.scheduler import JOB_RESULTADOS

    # Mismo bug real y mismo fix que `_job_top_picks` — ver esa docstring/comentario.
    async with httpx.AsyncClient() as client:
        from backend.api.services import resultados_scheduler

        with SessionLocal() as db:
            try:
                await resultados_scheduler.ejecutar_ciclo_resultados(db, client)
            except Exception:
                log.exception("Fallo _job_resultados")
                scheduler_repo.registrar_run(db, JOB_RESULTADOS, ok=False)
                raise
            scheduler_repo.registrar_run(db, JOB_RESULTADOS, ok=True)


async def _job_verificar_partidos() -> None:
    """Verifica solo cada pronóstico emitido: a inicio + 140 min del partido busca el resultado, lo guarda y califica todo lo enlazado (AU-2/AU-3).

    Corre cada 10 min y al arrancar (recupera lo que venció mientras el backend estaba apagado). Rescata antes a la cola lo que quedó sin resultado
    de antes de que existiera. Una fuente caída solo cuenta como intento; no detiene a las demás."""
    from backend.api.db import scheduler_repo
    from backend.api.routers.scheduler import JOB_VERIFICACION
    from backend.api.services import verificacion

    async with httpx.AsyncClient() as client:
        with SessionLocal() as db:
            try:
                verificacion.sembrar_pendientes(db)
                db.commit()
                resumen = await verificacion.procesar_vencidas(db, client)
            except Exception:
                log.exception("Fallo _job_verificar_partidos")
                scheduler_repo.registrar_run(db, JOB_VERIFICACION, ok=False)
                raise
            scheduler_repo.registrar_run(db, JOB_VERIFICACION, ok=True, detalle=f"revisadas={resumen['revisadas']} finales={resumen['final']} atrasadas={resumen['atrasadas']}")
            await _avisar_verificaciones_atrasadas(db, client, resumen["atrasadas"])


async def _job_ciclo_agente() -> None:
    """Cada 30 min: el agente orquesta el ciclo (descubrir, pronosticar con el bot y el modelo, analizar con la IA, verificar y seguir), lo vigila y lo guarda en memoria (`services/agente_ciclo.py`)."""
    from backend.api.db import scheduler_repo
    from backend.api.routers.scheduler import JOB_CICLO_AGENTE
    from backend.api.services import task_orchestrator

    try:
        resumen = await asyncio.to_thread(task_orchestrator.ciclo_agente)
    except Exception:
        log.exception("Fallo _job_ciclo_agente")
        with SessionLocal() as db:
            scheduler_repo.registrar_run(db, JOB_CICLO_AGENTE, ok=False)
        raise
    with SessionLocal() as db:
        scheduler_repo.registrar_run(db, JOB_CICLO_AGENTE, ok=resumen["estado"] != "fallo", detalle=f"estado={resumen['estado']} problemas={len(resumen['problemas'])}")


async def _job_latido() -> None:
    """Una marca por minuto de que el backend está vivo, con las cuotas conocidas; el coordinador (otro proceso) avisa si faltan (OP-1)."""
    from backend.api.services import ops_senales

    with SessionLocal() as db:
        ops_senales.latido(db)


async def _job_revision_modelo() -> None:
    """Cada hora: deriva del modelo y cadena de sellos, guardadas para que las señales no recalculen lo pesado."""
    from backend.api.services import ops_senales

    with SessionLocal() as db:
        ops_senales.revisar_modelo(db)


UMBRAL_ATRASADAS_AVISO = 5


async def _avisar_verificaciones_atrasadas(db, client, atrasadas: int) -> None:
    """Avisa al administrador UNA vez al día si hay varias verificaciones vencidas hace más de 90 min (el verificador no avanza: fuente caída o cuota agotada)."""
    from backend.api.db.cache import guardar_stats_cache, leer_stats_cache
    from backend.api.services.telegram_client import enviar_mensaje

    if atrasadas < UMBRAL_ATRASADAS_AVISO or not settings.SPORTS_ADMIN_ID:
        return
    clave = f"verificacion:aviso:{datetime.now(TZ_CHILE).strftime('%Y-%m-%d')}"
    if leer_stats_cache(db, clave) is not None:
        return
    guardar_stats_cache(db, clave, "aviso", {"atrasadas": atrasadas}, ttl_horas_override=30)
    await enviar_mensaje(client, settings.SPORTS_ADMIN_ID, f"⚠️ {atrasadas} verificaciones llevan más de 90 min vencidas: revisa las fuentes de resultados y la cuota (GET /health).")


async def _job_informe_diario(dias_atras: int = 0) -> None:
    """Fin de día (21:30 Chile): el informe comparativo de hoy (quién acertó más y en qué se diferencian el modelo, el bot y las referencias), guardado y enviado al administrador; a las 09:30 del día
    siguiente se recalcula el de ayer con los partidos nocturnos que ya cerraron (AUT-14)."""
    from backend.api.db import scheduler_repo
    from backend.api.db.cache import guardar_stats_cache
    from backend.api.routers.scheduler import JOB_INFORME_DIARIO
    from backend.api.services import informe_diario
    from backend.api.services.telegram_client import enviar_mensaje

    fecha = (datetime.now(TZ_CHILE) - timedelta(days=dias_atras)).strftime("%Y-%m-%d")
    async with httpx.AsyncClient() as client:
        with SessionLocal() as db:
            try:
                informe = informe_diario.generar(db, fecha)
                guardar_stats_cache(db, f"informe_diario:{fecha}", "informe_diario", informe, ttl_horas_override=24 * 365)
                if settings.SPORTS_ADMIN_ID and informe["partidos_con_pronostico"]:
                    await enviar_mensaje(client, settings.SPORTS_ADMIN_ID, informe_diario.texto(informe))
                scheduler_repo.registrar_run(db, JOB_INFORME_DIARIO, ok=True, detalle=f"{fecha}: {informe['partidos_cerrados']} cerrados de {informe['partidos_con_pronostico']}")
            except Exception:
                log.exception("Fallo _job_informe_diario")
                scheduler_repo.registrar_run(db, JOB_INFORME_DIARIO, ok=False)
                raise


async def _job_informe_semanal() -> None:
    """Domingo por la noche: el informe de aciertos de la semana (solo lo verificado solo), guardado y enviado al administrador (AU-6)."""
    from backend.api.db import scheduler_repo
    from backend.api.db.cache import guardar_stats_cache
    from backend.api.routers.scheduler import JOB_INFORME_SEMANAL
    from backend.api.services import informe_semanal
    from backend.api.services.telegram_client import enviar_mensaje

    async with httpx.AsyncClient() as client:
        with SessionLocal() as db:
            try:
                informe = informe_semanal.generar(db, dias=7)
                guardar_stats_cache(db, f"informe_semanal:{informe['ventana']['hasta'][:10]}", "informe_semanal", informe, ttl_horas_override=24 * 365)
                if settings.SPORTS_ADMIN_ID:
                    await enviar_mensaje(client, settings.SPORTS_ADMIN_ID, informe_semanal.texto(informe))
            except Exception:
                log.exception("Fallo _job_informe_semanal")
                scheduler_repo.registrar_run(db, JOB_INFORME_SEMANAL, ok=False)
                raise
            scheduler_repo.registrar_run(db, JOB_INFORME_SEMANAL, ok=True, detalle=f"cerrados={informe['embudo']['cerrados']}")




async def _job_actualizar_resultados_actuales() -> None:
    """06:15 (Chile): resultados de la temporada en curso desde football-data.co.uk → capa `actual` del conjunto de datos; el simulador y el modelo usan datos de hoy, no de la última descarga."""
    if not settings.RESULTADOS_ACTUALES_AUTOMATICO:
        return
    try:
        import asyncio

        from backend.api.services import simulador_propio

        try:
            from backend.scripts import actualizar_resultados_actuales as act
        except ImportError:  # la instalación pública no trae el actualizador (descarga de fuentes con licencia propia): se omite sin ruido
            log.info("el actualizador de resultados actuales no está en esta instalación: se omite")
            return

        r = await asyncio.to_thread(act.actualizar)
        simulador_propio.limpiar_cache()
        log.info("resultados actuales: %d partidos, escrito=%s", r["total"], r["escrito"])
    except Exception:  # noqa: BLE001 — sin red o la fuente caída: se sigue con lo que ya hay
        log.exception("no se pudieron actualizar los resultados actuales")


async def _job_estado_vivo() -> None:
    """06:40 y 13:40 (Chile): reconstruye en la base la memoria del modelo (estado por equipo de cada liga) con maestro + capa en vivo + capa actual, después de que entren los resultados nuevos."""
    if not settings.ESTADO_VIVO_AUTOMATICO:
        return
    try:
        import asyncio

        from backend.api.ml.laplace import estado_vivo

        def _reconstruir() -> dict:
            with SessionLocal() as db:
                return estado_vivo.reconstruir(db)

        r = await asyncio.to_thread(_reconstruir)
        log.info("estado vivo del modelo: %s", r)
    except Exception:  # noqa: BLE001 — sin esto el modelo sigue con el estado del artefacto
        log.exception("no se pudo reconstruir el estado vivo del modelo")


async def _job_avisos_favoritos() -> None:
    """Aviso de las 08:30 (Chile) con los partidos de hoy de los favoritos, solo a quien lo activó; apagado por defecto."""
    if not settings.AVISOS_FAVORITOS:
        return
    from backend.api.services import avisos_favoritos

    async with httpx.AsyncClient() as client:
        with SessionLocal() as db:
            try:
                from datetime import datetime

                ahora = datetime.now(TZ_CHILE)
                resumen = await avisos_favoritos.enviar_avisos(db, client, ahora.strftime("%Y-%m-%d"), pronostico=avisos_favoritos.pronostico_del_modelo, ahora=ahora)
                log.info("avisos de favoritos: %s", resumen)
            except Exception:  # noqa: BLE001 — un aviso fallido no debe afectar al resto del planificador
                log.exception("avisos de favoritos falló")


async def _job_avisos_resultados() -> None:
    """Final de los partidos ya avisados (MS-4): varias veces al día, solo en horario activo y solo si hay un final nuevo; apagado por defecto igual que los avisos."""
    if not settings.AVISOS_FAVORITOS:
        return
    from datetime import datetime

    from backend.api.services import avisos_favoritos

    async with httpx.AsyncClient() as client:
        with SessionLocal() as db:
            try:
                resumen = await avisos_favoritos.enviar_resultados(db, client, ahora=datetime.now(TZ_CHILE))
                if resumen["enviados"] or resumen["fallidos"]:
                    log.info("avisos de resultado: %s", resumen)
            except Exception:  # noqa: BLE001 — un aviso fallido no debe afectar al resto del planificador
                log.exception("avisos de resultado falló")


async def _job_verificar_fuentes() -> None:
    """Registra la salud de fuentes antes de los ciclos que consumen datos.

    Solo prueba proveedores gratuitos o de cuota diaria. La comprobación de The Odds API se
    mantiene manual porque una consulta de salud consume créditos mensuales.
    """
    from backend.api.db import scheduler_repo
    from backend.api.routers.scheduler import JOB_FUENTES_DEPORTIVAS
    from backend.api.services.source_health import verificar_fuentes

    async with httpx.AsyncClient() as client:
        with SessionLocal() as db:
            try:
                fuentes = await verificar_fuentes(db, client)
                configuradas = [f for f in fuentes if f["configurada"]]
                saludables = [f for f in configuradas if f["saludable"]]
                ok_todas = len(configuradas) == len(saludables)
                scheduler_repo.registrar_run(
                    db,
                    JOB_FUENTES_DEPORTIVAS,
                    ok=ok_todas,
                    detalle=f"{len(saludables)}/{len(configuradas)} fuentes configuradas saludables",
                )
                if configuradas and not ok_todas:
                    from backend.api.services.alerting import emitir_alerta

                    fallidas = [
                        {"fuente": f["fuente"], "detalle": f.get("detalle")}
                        for f in configuradas
                        if not f["saludable"]
                    ]
                    emitir_alerta(
                        "fuentes_deportivas_degradadas",
                        {
                            "saludables": len(saludables),
                            "configuradas": len(configuradas),
                            "fallidas": fallidas,
                        },
                    )
                _alertar_creditos_odds(db)
            except Exception:
                log.exception("Fallo _job_verificar_fuentes")
                scheduler_repo.registrar_run(db, JOB_FUENTES_DEPORTIVAS, ok=False)


async def _job_refresco_cuotas() -> None:
    """Refresca las cuotas (The Odds API) y las tablas de posiciones (football-data) de los partidos de hoy y mañana, dentro de un tope diario.

    Refresca odds (The Odds API) y standings (football-data) de los partidos de hoy/mañana
    dentro de un tope diario de peticiones — ver `services/refresco_cuotas.py`. Antes nada
    renovaba esa caché fuera de un análisis de usuario: la auditoría 2026-10-06 encontró las 79
    odds y las 9 standings cacheadas expiradas (la última del 2026-09-28)."""
    from backend.api.db import scheduler_repo
    from backend.api.routers.scheduler import JOB_REFRESCO_CUOTAS
    from backend.api.services import refresco_cuotas

    async with httpx.AsyncClient() as client:
        with SessionLocal() as db:
            try:
                resumen = await refresco_cuotas.ejecutar_refresco_cuotas(db, client)
                scheduler_repo.registrar_run(
                    db, JOB_REFRESCO_CUOTAS, ok=resumen["ok"], detalle=refresco_cuotas.detalle_corto(resumen)
                )
            except Exception:
                log.exception("Fallo _job_refresco_cuotas")
                scheduler_repo.registrar_run(db, JOB_REFRESCO_CUOTAS, ok=False)


async def _job_colectar_resultados() -> None:
    """Guarda los marcadores finales recientes y los partidos programados para que la capa en vivo de los modelos crezca sola.

    Colector diario de resultados (02:30 y 12:30 hora Chile), independiente del tráfico de usuarios:
    guarda los marcadores finales de los últimos 3 días y los programados de hoy/mañana para que la capa
    en vivo de los modelos hispanohablantes crezca sola — ver `services/colector_resultados.py`.

    Tope diario de peticiones (`LAPLACE_COLECTOR_MAX_PETICIONES_DIA`), apagable con
    `LAPLACE_COLECTOR_ACTIVO=0`. Tras colectar exporta la capa en vivo (solo librería estándar, sin
    numpy/scipy); el reentrenamiento queda en `_job_reajustar_modelos`. Nunca rompe el backend."""
    from backend.api.db import scheduler_repo
    from backend.api.routers.scheduler import JOB_COLECTOR_RESULTADOS
    from backend.api.services import colector_resultados

    if not colector_resultados.colector_activo():
        log.info("_job_colectar_resultados desactivado (LAPLACE_COLECTOR_ACTIVO)")
        return
    async with httpx.AsyncClient() as client:
        with SessionLocal() as db:
            try:
                resumen = await colector_resultados.ejecutar_colector(db, client)
                exportacion = await asyncio.to_thread(colector_resultados.exportar_capa_vivo)
                scheduler_repo.registrar_run(
                    db, JOB_COLECTOR_RESULTADOS, ok=resumen["ok"] and exportacion["ok"],
                    detalle=f"{colector_resultados.detalle_corto(resumen)}; {exportacion['detalle']}"[:500],
                )
            except Exception:
                log.exception("Fallo _job_colectar_resultados")
                scheduler_repo.registrar_run(db, JOB_COLECTOR_RESULTADOS, ok=False, detalle="excepcion inesperada")


async def _job_reajustar_modelos() -> None:
    """Reajusta cada semana los modelos Dixon-Coles con los resultados verificados y reemplaza el artefacto solo si la validación pasa.

    Reajuste semanal de los Dixon-Coles con los resultados que el propio bot verifica (capa en vivo):
    exporta `resultados_partidos`/`partidos_dia` terminados, reentrena las ligas afectadas, VALIDA y
    reemplaza el artefacto de forma atómica solo si la validación pasa — ver `ml/reajuste.py`.

    Corre en un subproceso con el Python de `LAPLACE_PYTHON_ML` (el servidor no tiene numpy/scipy) y
    degrada con ok=False si faltan; nunca rompe el backend. `LAPLACE_REAJUSTE_AUTOMATICO=0` lo apaga.
    El `modelo_historico` en ejecución recoge el artefacto nuevo sin reiniciar (firma de archivos)."""
    from backend.api.db import scheduler_repo
    from backend.api.ml import job_reajuste
    from backend.api.routers.scheduler import JOB_REAJUSTE_MODELOS

    if not job_reajuste.reajuste_activo():
        log.info("_job_reajustar_modelos desactivado (LAPLACE_REAJUSTE_AUTOMATICO)")
        return
    with SessionLocal() as db:
        try:
            resultado = await asyncio.to_thread(job_reajuste.ejecutar_reajuste)
            scheduler_repo.registrar_run(db, JOB_REAJUSTE_MODELOS, ok=resultado["ok"], detalle=resultado["detalle"])
        except Exception:
            log.exception("Fallo _job_reajustar_modelos")
            scheduler_repo.registrar_run(db, JOB_REAJUSTE_MODELOS, ok=False, detalle="excepcion inesperada")


async def _job_modelo_laplace() -> None:
    """Evalúa cada día el modelo Laplace (sombra y activo) contra los resultados verificados y avisa al reunir evidencia. La lógica vive en `ml/laplace/jobs.py`."""
    from backend.api.ml.laplace import jobs

    await jobs.evaluar_modelo_diario(SessionLocal)


async def _job_reentreno_laplace() -> None:
    """Reentrena cada semana el modelo Laplace en un subproceso y lo promueve solo si pasa las guardas. La lógica vive en `ml/laplace/jobs.py`."""
    from backend.api.ml.laplace import jobs

    await jobs.reentrenar_semanal(SessionLocal)


async def _job_reset_jobs_colgados() -> None:
    """Marca como error los análisis que quedaron en «procesando» porque el proceso murió a mitad.

    Recuperación de jobs huérfanos: si el proceso muere a mitad de un análisis (crash, OOM,
    redeploy) el job queda en 'procesando' para siempre — nada lo reintentaba ni lo marcaba
    como error. `db/jobs_repo.py::reset_jobs_colgados` ya existía pero ningún cron ni router la
    llamaba (hallazgo real de la auditoría 2026-09-09 — ver el registro de decisiones del proyecto). Corre
    cada 15 min."""
    from backend.api.db import jobs_repo

    with SessionLocal() as db:
        resultado = jobs_repo.reset_jobs_colgados(db, timeout_min=15)
        if resultado["reseteados"]:
            from backend.api.services import jobs_recuperacion

            async with httpx.AsyncClient() as client:
                await jobs_recuperacion.notificar_interrumpidos(client, resultado["detalle"])
            log.warning(
                "reset_jobs_colgados: %d job(s) huérfano(s) marcados como error: %s",
                resultado["reseteados"], [d["job_id"] for d in resultado["detalle"]],
            )


async def _job_purga_datos_viejos() -> None:
    """Purga `partidos_dia` de más de 90 días y la caché de estadísticas vencida.

    Purga `partidos_dia` > 90 días (`db/partidos_repo.py::limpiar_partidos_dia_viejos`) y
    `stats_cache` expirado (`db/cache.py::limpiar_stats_cache_expirado`) — ninguna de las dos
    corría automática desde que se migró de n8n (sin cron) a FastAPI: existían pero ningún
    router ni scheduler las llamaba (hallazgo real de la auditoría 2026-09-09, ver
    el registro de decisiones del proyecto, mismo patrón que `_job_reset_jobs_colgados`). Corre una vez al día
    de madrugada (hora Chile) para que las tablas no crezcan sin límite.

    Verificado contra la BD real antes de cablear este job (`.claude/rules/database-safety.md`):
    hoy `partidos_dia` solo tiene ~3 días de histórico (0 filas superan los 90 días) y
    `stats_cache` tiene 31 filas totales — no es una purga masiva sorpresiva la primera vez que
    corre."""
    from backend.api.db import cache, partidos_repo

    with SessionLocal() as db:
        n_partidos = partidos_repo.limpiar_partidos_dia_viejos(db)
        n_cache = cache.limpiar_stats_cache_expirado(db)
        log.info(
            "purga_datos_viejos: %d fila(s) de partidos_dia (>90 días) + %d fila(s) de "
            "stats_cache (expiradas) borradas",
            n_partidos, n_cache,
        )


async def _job_laplace_agents() -> None:
    """Auto-evaluación diaria del motor: el sistema se analiza a sí mismo sin depender del tráfico de usuarios.

    Auto-evaluación diaria (2026-09-09, reubicado 2026-09-10 a `laplace-agents/` — ver
    `laplace_agents/core.py` y su README): el sistema se analiza a sí mismo, sin depender de
    que un usuario real pida algo — antes de esto, la calibración del motor dependía 100% del
    tráfico de usuarios (hallazgo real de la auditoría, ver el registro de decisiones del proyecto). Corre a
    las 8am Chile, antes del cron de Top Picks (9am) — para cuando un usuario real pregunte por
    un partido de liga conocida más tarde en el día, la mayoría ya está pre-analizado y
    cacheado.

    2026-09-10 — respeta `settings.LAPLACE_AGENTS_ACTIVO` (default `True`, no cambia el
    comportamiento actual): si está en `False`, se saltea el ciclo real y solo loguea — no
    cuenta como error (no llama a `scheduler_repo.registrar_run`, para no ensuciar
    `GET /api/v1/scheduler/status` con corridas que nunca ocurrieron de verdad)."""
    if not settings.LAPLACE_AGENTS_ACTIVO:
        log.info("_job_laplace_agents: saltado — LAPLACE_AGENTS_ACTIVO=False en la config")
        return

    from backend.api.db import scheduler_repo
    from backend.api.routers.scheduler import JOB_LAPLACE_AGENTS

    import laplace_agents

    # Mismo bug real y mismo fix que `_job_top_picks` — ver esa docstring/comentario.
    async with httpx.AsyncClient() as client:
        with SessionLocal() as db:
            try:
                resumen = await laplace_agents.ejecutar_ciclo_autoevaluacion(db, client)
                scheduler_repo.registrar_run(
                    db, JOB_LAPLACE_AGENTS, ok=True,
                    detalle=f"{resumen['analizados']}/{resumen['candidatos_liga_conocida']} analizados, {resumen['errores']} errores",
                )
            except Exception:
                log.exception("Fallo _job_laplace_agents")
                scheduler_repo.registrar_run(db, JOB_LAPLACE_AGENTS, ok=False)
                raise
