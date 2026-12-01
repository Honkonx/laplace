"""Los trabajos diarios que se pierden por arrancar tarde se recuperan al encender (día de prueba 2026-11-23: el equipo arrancó a las 09:40 y Top Picks de las 09:00 y el refresco de
cuotas de las 07:15 no corrieron nunca). El reloj es un parámetro; las horas de Chile se calculan con su zona real, verano e invierno."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from backend.api.services import recuperacion_trabajos as rt

CHILE = ZoneInfo("America/Santiago")


def _chile(texto: str) -> datetime:
    """Una hora de pared de Chile como instante UTC con zona."""
    return datetime.fromisoformat(texto).replace(tzinfo=CHILE).astimezone(timezone.utc)


def _utc_naive(texto: str) -> datetime:
    return _chile(texto).replace(tzinfo=None)


TODOS = {n: None for n, _h, _m in rt.CALENDARIO}


def test_arrancar_a_las_9_40_recupera_lo_de_la_manana_en_el_orden_en_que_tocaba():
    perdidos = rt.perdidos(_chile("2026-11-23T09:40"), TODOS)
    assert perdidos == ["colector_resultados", "refresco_cuotas", "fuentes_deportivas_health", "modelo_laplace_sombra", "laplace_agents_autoeval", "wfd_top_picks"]


def test_lo_que_ya_corrio_despues_de_su_hora_no_se_repite():
    ultimos = {**TODOS, "refresco_cuotas": _utc_naive("2026-11-23T07:20"), "wfd_top_picks": _utc_naive("2026-11-23T09:01")}
    perdidos = rt.perdidos(_chile("2026-11-23T09:40"), ultimos)
    assert "refresco_cuotas" not in perdidos and "wfd_top_picks" not in perdidos and "colector_resultados" in perdidos


def test_un_exito_de_ayer_no_cuenta_para_hoy():
    ultimos = {**TODOS, "wfd_top_picks": _utc_naive("2026-11-22T09:01")}
    assert "wfd_top_picks" in rt.perdidos(_chile("2026-11-23T09:40"), ultimos)


def test_antes_de_la_primera_hora_del_dia_no_hay_nada_que_recuperar():
    assert rt.perdidos(_chile("2026-11-23T01:00"), TODOS) == []


def test_antes_de_que_toque_no_se_adelanta_nada():
    perdidos = rt.perdidos(_chile("2026-11-23T08:50"), TODOS)
    assert "wfd_top_picks" not in perdidos and "laplace_agents_autoeval" in perdidos and "fuentes_deportivas_health" in perdidos


def test_en_invierno_con_otro_desfase_se_comporta_igual():
    # julio: Chile en UTC-4; 09:40 de pared es 13:40 UTC. Un éxito a las 09:01 de pared de Top Picks lo cuenta; la gente no tiene que saber el desfase.
    ultimos = {**TODOS, "wfd_top_picks": _utc_naive("2026-07-14T09:01")}
    perdidos = rt.perdidos(_chile("2026-07-14T09:40"), ultimos)
    assert "wfd_top_picks" not in perdidos and "refresco_cuotas" in perdidos


def test_recuperar_corre_cada_trabajo_perdido_una_vez_y_en_orden(monkeypatch):
    corridos: list[str] = []

    def fabrica(nombre):
        async def correr():
            corridos.append(nombre)
        return correr

    funciones = {n: fabrica(n) for n in TODOS}
    monkeypatch.setattr(rt, "_ultimos_exitos", lambda: {**TODOS, "refresco_cuotas": _utc_naive("2026-11-23T07:20")})
    monkeypatch.setattr(rt, "_modo_activo", lambda: True)
    hechos = asyncio.run(rt.recuperar(funciones, ahora=_chile("2026-11-23T09:40"), pausa_s=0))
    assert hechos == corridos == ["colector_resultados", "fuentes_deportivas_health", "modelo_laplace_sombra", "laplace_agents_autoeval", "wfd_top_picks"]


def test_con_el_modo_automatico_en_pausa_no_se_recupera_nada(monkeypatch):
    corridos: list[str] = []

    async def correr():
        corridos.append("x")

    monkeypatch.setattr(rt, "_ultimos_exitos", lambda: TODOS)
    monkeypatch.setattr(rt, "_modo_activo", lambda: False)
    assert asyncio.run(rt.recuperar({n: correr for n in TODOS}, ahora=_chile("2026-11-23T09:40"), pausa_s=0)) == [] and corridos == []


def test_un_trabajo_que_falla_no_detiene_a_los_demas(monkeypatch):
    corridos: list[str] = []

    async def malo():
        raise RuntimeError("sin red")

    def fabrica(nombre):
        async def correr():
            corridos.append(nombre)
        return correr

    funciones = {n: fabrica(n) for n in TODOS}
    funciones["refresco_cuotas"] = malo
    monkeypatch.setattr(rt, "_ultimos_exitos", lambda: TODOS)
    monkeypatch.setattr(rt, "_modo_activo", lambda: True)
    hechos = asyncio.run(rt.recuperar(funciones, ahora=_chile("2026-11-23T09:40"), pausa_s=0))
    assert "refresco_cuotas" not in hechos and "wfd_top_picks" in hechos and "wfd_top_picks" in corridos
