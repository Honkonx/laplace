"""El planificador REAL con reloj virtual (plan 15, `CP-1`, antes `PASADO-8` del plan F): ventanas que cruzan el cambio de horario de Chile.

Hallazgo que motivó esta prueba: con `CronTrigger(minute="*/10", timezone=America/Santiago)` APScheduler, al repetirse la hora de las 23:00 locales (fin del horario de verano), compara horas
locales sin mirar el desfase y deja de disparar el trabajo cerca de una hora (y el trigger devuelve instantes que retroceden). Los trabajos de «cada N minutos» van por eso en UTC.

Se usan los triggers que registra `main._registrar_trabajos`, el `AsyncIOScheduler` de APScheduler y el job real `_job_verificar_partidos` (cola de verificación y base con las migraciones
reales). Lo único sustituido es el reloj (en APScheduler y en el servicio de verificación) y la fuente de resultados, que entrega el marcador oculto solo a inicio + 140 min."""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from apscheduler.events import EVENT_JOB_EXECUTED
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.schedulers.base import STATE_PAUSED, STATE_RUNNING
from apscheduler.triggers.cron import CronTrigger

from backend.api import jobs_programados, main
from backend.api.core.horario import a_texto_utc
from backend.api.ml.laplace import repeticion as rep
from backend.api.models.verificacion import Verificacion
from backend.api.services import verificacion

CHILE = ZoneInfo("America/Santiago")
# Chile pasa a horario de verano el domingo 2026-09-06 a las 00:00 locales (UTC-4 a UTC-3), 04:00 UTC; y lo deja el sábado 2026-04-04 a las 24:00 locales (UTC-3 a UTC-4), 03:00 UTC del domingo.
CAMBIOS = {"entra el horario de verano": datetime(2026, 9, 6, 4, 0), "sale el horario de verano": datetime(2026, 4, 5, 3, 0)}


class _Registro:
    """Hace de planificador solo para recoger lo que `_registrar_trabajos` registra."""

    def __init__(self):
        self.trabajos: dict[str, tuple] = {}

    def add_job(self, func, trigger, **kw):
        self.trabajos[kw["id"]] = (func, trigger)


def _trabajos_de_produccion(monkeypatch) -> dict[str, tuple]:
    monkeypatch.setattr(main.settings, "AGENTE_CICLO_ACTIVO", True)
    r = _Registro()
    main._registrar_trabajos(r)  # noqa: SLF001
    return r.trabajos


# El reloj virtual nunca marca un minuto exacto: en la hora ambigua (23:00 locales, que se repite) Python no da por iguales dos instantes de distinta zona (PEP 495) y APScheduler,
# que compara `now` con el disparo previo, no avanzaría. El reloj real tiene microsegundos, así que en producción no ocurre; el reloj virtual lo imita con medio segundo.
DESFASE = timedelta(milliseconds=500)


class RelojVirtual:
    """Hace de módulo `datetime` para APScheduler: solo se le pide `now(tz)`."""

    def __init__(self, utc: datetime):
        self.utc = utc   # naive, en UTC

    def now(self, tz=None):
        aware = self.utc.replace(tzinfo=timezone.utc)
        return aware.astimezone(tz) if tz else aware


def _disparos_consecutivos(trigger, desde_utc: datetime, n: int) -> list[datetime]:
    ahora, previo, vistos = desde_utc.replace(tzinfo=timezone.utc), None, []
    for _ in range(n):
        siguiente = trigger.get_next_fire_time(previo, ahora)
        if siguiente is None:
            break
        vistos.append(siguiente.astimezone(timezone.utc))
        previo, ahora = siguiente, siguiente + timedelta(seconds=1)
    return vistos


# ---------------------------------------------------------------- rápido: ningún trigger retrocede al cruzar el cambio
@pytest.mark.parametrize("nombre", list(CAMBIOS))
def test_los_disparos_de_todos_los_trabajos_avanzan_siempre_al_cruzar_el_cambio_de_horario(monkeypatch, nombre):
    malos = []
    for id_, (_func, trigger) in _trabajos_de_produccion(monkeypatch).items():
        if not isinstance(trigger, CronTrigger):
            continue
        vistos = _disparos_consecutivos(trigger, CAMBIOS[nombre] - timedelta(hours=2), 80)
        if any(b <= a for a, b in zip(vistos, vistos[1:])):
            malos.append(id_)
    assert malos == [], f"{nombre}: estos trabajos disparan instantes repetidos o hacia atrás: {malos}"


# ---------------------------------------------------------------- el planificador real con la cola de verificación
@pytest.fixture()
def fabrica(base_migrada, monkeypatch):
    f = base_migrada("head")
    monkeypatch.setattr(main, "SessionLocal", f)
    return f


def _correr_ventana(fabrica, monkeypatch, desde: datetime, horas: int, primer_inicio: datetime, partidos: int) -> dict:
    trigger = _trabajos_de_produccion(monkeypatch)["verificar_partidos"][1]
    reloj = RelojVirtual(desde)
    monkeypatch.setattr("apscheduler.schedulers.base.datetime", reloj)
    monkeypatch.setattr("apscheduler.executors.base.datetime", reloj)
    monkeypatch.setattr(verificacion, "utc_ahora", lambda: reloj.now(timezone.utc))
    programados, ocultos = [], {}
    for i in range(partidos):
        inicio = primer_inicio + timedelta(hours=i)
        pid = f"V{i:02d}"
        programados.append(rep.Programado(pid, "E0", f"Local {i}", f"Visitante {i}", inicio.toordinal(), inicio))
        ocultos[pid] = (i % 4, (i + 1) % 3)
    fuente = rep.FuenteOculta(programados, ocultos)
    monkeypatch.setattr(verificacion, "FuenteReal", lambda db: fuente)

    async def _no_avisar(db, client, atrasadas):   # el aviso por Telegram no es parte de lo medido
        return None
    monkeypatch.setattr(jobs_programados, "_avisar_verificaciones_atrasadas", _no_avisar)

    with fabrica() as db:
        for p in programados:
            assert verificacion.encolar_seguro(db, partido_id=p.partido_id, fecha_partido=p.inicio.strftime("%Y-%m-%d"), local=p.local, visitante=p.visitante, liga=p.liga,
                                               inicio_utc=a_texto_utc(p.inicio), origen="bot", ahora=desde)
        db.commit()

    disparos: list[datetime] = []

    async def _semana():
        sch = AsyncIOScheduler(timezone=CHILE)
        sch.add_job(jobs_programados._job_verificar_partidos, trigger, id="verificar_partidos")
        sch.add_listener(lambda ev: disparos.append(reloj.utc), EVENT_JOB_EXECUTED)
        sch.start(paused=True)
        sch.state = STATE_RUNNING             # sin temporizadores reales: el reloj lo mueve la prueba
        sch.wakeup = lambda: None
        ejecutor = sch._lookup_executor("default")
        t = desde
        while t <= desde + timedelta(hours=horas):
            reloj.utc, fuente.reloj = t + DESFASE, t + DESFASE
            sch._process_jobs()
            while ejecutor._pending_futures:
                await asyncio.sleep(0)
            t += timedelta(minutes=1)
        sch.state = STATE_PAUSED

    asyncio.run(_semana())
    with fabrica() as db:
        filas = {v.partido_id: v for v in db.query(Verificacion).all()}
        cola = verificacion.estado_cola(db, desde + timedelta(hours=horas + 1))
    return {"filas": filas, "cola": cola, "disparos": disparos, "programados": programados, "ocultos": ocultos}


@pytest.mark.parametrize("nombre,desde,primer_inicio", [
    ("entra el horario de verano", datetime(2026, 9, 6, 0, 0), datetime(2026, 9, 5, 23, 5)),
    ("sale el horario de verano", datetime(2026, 4, 4, 23, 0), datetime(2026, 4, 4, 22, 5)),
])
def test_el_planificador_real_verifica_a_inicio_mas_140_min_a_ambos_lados_del_cambio_de_horario(fabrica, monkeypatch, nombre, desde, primer_inicio):
    # Antes de correr la ventana con el planificador real (que con un disparo hacia atrás podría no terminar), se exige lo rápido.
    vistos = _disparos_consecutivos(_trabajos_de_produccion(monkeypatch)["verificar_partidos"][1], CAMBIOS[nombre] - timedelta(hours=2), 40)
    assert all(b > a for a, b in zip(vistos, vistos[1:])), f"{nombre}: el trigger de la verificación retrocede"
    # Por defecto 10 h alrededor del cambio (rápido); con LAPLACE_VENTANA_HORAS=168 se repite una semana completa (medición puntual, ~9 min por caso).
    horas = int(os.environ.get("LAPLACE_VENTANA_HORAS", "10"))
    partidos = 7 if horas <= 10 else horas // 2
    r = _correr_ventana(fabrica, monkeypatch, desde, horas, primer_inicio, partidos=partidos)
    # la ventana de verdad cruza el cambio de horario
    fin = desde + timedelta(hours=horas)
    desfases = {desde.replace(tzinfo=timezone.utc).astimezone(CHILE).utcoffset(), fin.replace(tzinfo=timezone.utc).astimezone(CHILE).utcoffset()}
    assert len(desfases) == 2, f"{nombre}: la ventana no cruza el cambio de horario"
    # 0 atrasadas y todo cerrado
    assert r["cola"]["atrasadas"] == 0 and r["cola"]["por_estado"] == {"final": partidos}, r["cola"]
    # cada verificación cae en el primer disparo del planificador >= inicio + 140 min, con el marcador oculto
    disparos = sorted(set(r["disparos"]))
    for p in r["programados"]:
        v = r["filas"][p.partido_id]
        vencimiento = p.inicio + timedelta(minutes=verificacion.DURACION_PARTIDO_MIN)
        esperado = next(d for d in disparos if d >= vencimiento)
        assert v.estado == "final" and v.resuelto_en == a_texto_utc(esperado), (p.partido_id, v.resuelto_en, esperado)
        assert (v.goles_local, v.goles_visitante) == r["ocultos"][p.partido_id]
        assert timedelta(0) <= esperado - vencimiento < timedelta(minutes=10)
    # el planificador no se salta ni duplica un disparo al cruzar el cambio: separación exacta de 10 minutos en UTC
    assert {int((b - a).total_seconds()) for a, b in zip(disparos, disparos[1:])} == {600}, f"{nombre}: separaciones distintas de 10 min"
    assert len(disparos) == horas * 6 + 1
