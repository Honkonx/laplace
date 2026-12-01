"""services/recuperacion_trabajos.py — recupera los trabajos diarios que se perdieron por arrancar tarde.

El planificador guarda sus trabajos en memoria: si el sistema arranca a las 09:40, lo de las 07:15 (refresco de cuotas) y las 09:00 (Top Picks) no corre nunca ese día (día de prueba
2026-11-23: el consenso del bot no pronosticó nada por eso). Al arrancar se mira, por cada trabajo diario, cuál fue su última hora programada de HOY (hora de Chile, con su zona real) y
si no tiene un éxito posterior en `scheduler_runs`, se corre una vez, en el orden en que tocaba. Respeta el modo automático (en pausa no recupera nada) y un trabajo que falla no detiene a los demás.
Solo los trabajos que producen datos; no los avisos a personas (llegarían a deshora).
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

log = logging.getLogger("laplace.recuperacion")

TZ_CHILE = ZoneInfo("America/Santiago")
# (nombre en `scheduler_runs`, horas de Chile en que corre, minuto) — igual que `main._registrar_trabajos`.
CALENDARIO: tuple[tuple[str, tuple[int, ...], int], ...] = (
    ("colector_resultados", (2, 12), 30),
    ("refresco_cuotas", (7, 15), 15),
    ("fuentes_deportivas_health", (7,), 30),
    ("modelo_laplace_sombra", (7, 16), 45),
    ("laplace_agents_autoeval", (8,), 0),
    ("wfd_top_picks", (9,), 0),
)
PAUSA_ENTRE_TRABAJOS_S = 20.0


def _ultima_hora_de_hoy(ahora: datetime, horas: tuple[int, ...], minuto: int) -> datetime | None:
    """La última hora programada de HOY (en Chile) que ya pasó, como instante UTC con zona; None si hoy todavía no tocó ninguna."""
    ahora_chile = ahora.astimezone(TZ_CHILE)
    candidatas = [datetime(ahora_chile.year, ahora_chile.month, ahora_chile.day, h, minuto, tzinfo=TZ_CHILE) for h in sorted(horas)]
    pasadas = [c for c in candidatas if c.astimezone(timezone.utc) <= ahora]
    return pasadas[-1].astimezone(timezone.utc) if pasadas else None


def perdidos(ahora: datetime, ultimos_exitos: dict[str, datetime | None], calendario=CALENDARIO) -> list[str]:
    """Trabajos cuya última hora de hoy ya pasó sin un éxito posterior, en el orden en que tocaban. `ultimos_exitos` trae instantes UTC sin zona."""
    pendientes: list[tuple[datetime, str]] = []
    for nombre, horas, minuto in calendario:
        toco = _ultima_hora_de_hoy(ahora, horas, minuto)
        if toco is None:
            continue
        ultimo = ultimos_exitos.get(nombre)
        if ultimo is None or ultimo.replace(tzinfo=timezone.utc) < toco:
            pendientes.append((toco, nombre))
    return [nombre for _toco, nombre in sorted(pendientes)]


def _ultimos_exitos() -> dict[str, datetime | None]:
    from backend.api.core.horario import a_utc
    from backend.api.db import scheduler_repo
    from backend.api.db.session import SessionLocal

    salida: dict[str, datetime | None] = {}
    db = SessionLocal()
    try:
        for nombre, _horas, _minuto in CALENDARIO:
            ok = scheduler_repo.ultimo_run_exitoso(db, nombre)
            instante = a_utc(ok.ejecutado_en) if ok else None
            salida[nombre] = instante.replace(tzinfo=None) if instante else None
    finally:
        db.close()
    return salida


def _modo_activo() -> bool:
    from backend.api.db.session import SessionLocal
    from backend.api.services import modo_automatico

    db = SessionLocal()
    try:
        return modo_automatico.esta_activo(db)
    finally:
        db.close()


async def recuperar(funciones: dict[str, Callable[[], Awaitable[None]]], ahora: datetime | None = None, pausa_s: float = PAUSA_ENTRE_TRABAJOS_S) -> list[str]:
    """Corre una vez cada trabajo perdido de hoy. Devuelve los que se corrieron sin error. Con el modo automático en pausa no hace nada."""
    ahora = (ahora or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if not _modo_activo():
        log.info("recuperación: el modo automático está en pausa; no se recupera nada")
        return []
    lista = [n for n in perdidos(ahora, _ultimos_exitos()) if n in funciones]
    if lista:
        log.info("recuperación: trabajos de hoy que no corrieron: %s", ", ".join(lista))
    hechos: list[str] = []
    for i, nombre in enumerate(lista):
        if i and pausa_s:
            await asyncio.sleep(pausa_s)   # no apilar el trabajo pesado sobre el arranque
        try:
            await funciones[nombre]()
            hechos.append(nombre)
        except Exception:  # noqa: BLE001 — un trabajo que falla no detiene a los demás
            log.warning("recuperación: %s falló", nombre, exc_info=True)
    return hechos


