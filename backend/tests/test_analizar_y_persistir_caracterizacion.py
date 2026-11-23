"""DT-2: caracterizacion de `analizar_y_persistir` (plan C). Seis escenarios con la salida guardada ANTES de dividir la funcion en pasos: si el refactor cambia una sola cifra, un texto o una fila, falla.

Para regenerar la linea base (solo si el comportamiento cambia A PROPOSITO): LAPLACE_GENERAR_BASE=1 pytest backend/tests/test_analizar_y_persistir_caracterizacion.py
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text
from test_degradacion_sin_datos import _datos_base

from backend.api.core.config import settings
from backend.api.db import consenso_ia_repo
from backend.api.services import analisis_completo
from backend.api.services.ai_client import AnalisisIAError

BASE = Path(__file__).with_name("caracterizacion_analisis.json")
TEXTO_IA = "El local llega mejor en forma y el mercado lo respalda. Pick: Local. Confianza media."
CON_DATOS = dict(fuente_goles="stats_equipo_real", forma_datos_reales=True, odds_disponibles=True, odds_info="Local 1.80 / Empate 3.50 / Visitante 4.50")


def _ia_ok(monkeypatch):
    async def generar(prompt, *a, **k):
        return TEXTO_IA

    monkeypatch.setattr(analisis_completo, "generar_texto_ia", generar)
    monkeypatch.setattr(consenso_ia_repo, "leer_validado", lambda db, match_id: None)


def _ia_falla(monkeypatch):
    async def generar(prompt, *a, **k):
        raise AnalisisIAError("todos los proveedores fallaron")

    monkeypatch.setattr(analisis_completo, "generar_texto_ia", generar)
    monkeypatch.setattr(consenso_ia_repo, "leer_validado", lambda db, match_id: None)


def _ia_validada(monkeypatch):
    monkeypatch.setattr(consenso_ia_repo, "leer_validado", lambda db, match_id: {"texto_ia": TEXTO_IA})


ESCENARIOS = {
    "sin_datos": (dict(), True, None),
    "exploratoria_va_al_laboratorio": (dict(fuente_goles="stats_equipo_real", forma_datos_reales=True), False, None),
    "solo_mercado_con_ia": (dict(odds_disponibles=True, odds_info="Local 1.80 / Empate 3.50 / Visitante 4.50"), True, _ia_ok),
    "solo_estadisticas_de_equipo": (dict(fuente_goles="stats_equipo_real"), False, None),
    "completo_sin_ia": (CON_DATOS, False, None),
    "completo_con_ia": (CON_DATOS, True, _ia_ok),
    "completo_con_ia_validada_por_otros": (CON_DATOS, True, _ia_validada),
    "completo_con_ia_que_falla": (CON_DATOS, True, _ia_falla),
}


def _correr(db, extra: dict, con_ia: bool) -> dict:
    d = _datos_base(**extra)

    async def _run():
        async with httpx.AsyncClient() as client:
            return await analisis_completo.analizar_y_persistir(db, client, match_id="car-1", local=d["local"], visitante=d["visitante"], liga=d["liga"],
                                                                fecha="20261010", con_ia=con_ia, usuario_id="u", datos_enriquecidos=d)

    return asyncio.run(_run())


VOLATILES = {"calculado_en"}


def _sin_volatiles(x):
    """Quita lo que cambia entre corridas y la etiqueta del motor numérico: con numpy y scipy el Poisson dice `scipy`, sin ellos (instalación estándar) dice `math_puro`; las cifras son las mismas."""
    if isinstance(x, str):
        return re.sub(r"\b(scipy|math_puro)\b", "MOTOR", x)
    if isinstance(x, dict):
        return {k: _sin_volatiles(v) for k, v in x.items() if k not in VOLATILES}
    if isinstance(x, list):
        return [_sin_volatiles(v) for v in x]
    return x


def _normal(r: dict, filas: int) -> dict:
    """La salida completa, con lo que cambia entre corridas (marcas de tiempo) fuera."""
    return json.loads(json.dumps(_sin_volatiles({"filas_analisis_comparativo": filas, "salida": r}), sort_keys=True, ensure_ascii=False, default=str))


@pytest.mark.parametrize("nombre", sorted(ESCENARIOS))
def test_la_salida_no_cambia(nombre, db_session, monkeypatch):
    extra, con_ia, preparar = ESCENARIOS[nombre]
    monkeypatch.setattr(settings, "AI_CRITICO", False)
    monkeypatch.setattr(settings, "AI_ANALISIS_JSON", False)
    if preparar:
        preparar(monkeypatch)
    r = _correr(db_session, extra, con_ia)
    filas = db_session.execute(text("select count(*) from analisis_comparativo")).scalar()
    actual = _normal(r, filas)
    if os.environ.get("LAPLACE_GENERAR_BASE"):
        previo = json.loads(BASE.read_text(encoding="utf-8")) if BASE.exists() else {}
        previo[nombre] = actual
        BASE.write_text(json.dumps(previo, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
        return
    esperado = _sin_volatiles(json.loads(BASE.read_text(encoding="utf-8"))[nombre])
    assert actual == esperado


def test_los_escenarios_cubren_las_ramas_que_se_dividen():
    base = json.loads(BASE.read_text(encoding="utf-8"))
    assert set(base) == set(ESCENARIOS)
    s = {k: v["salida"] for k, v in base.items()}
    assert s["sin_datos"]["pick_final"] == "Sin pronóstico" and s["sin_datos"]["combinado"] is None            # rama sin datos
    assert s["completo_sin_ia"]["combinado"] is None and s["completo_sin_ia"]["ia_llamada_real"] is False       # sin IA
    assert s["completo_con_ia"]["combinado"] is not None and s["completo_con_ia"]["ia_llamada_real"] is True    # IA llamada
    assert s["completo_con_ia_validada_por_otros"]["combinado"] is not None and s["completo_con_ia_validada_por_otros"]["ia_llamada_real"] is False   # servida del consenso
    assert s["completo_con_ia_que_falla"]["combinado"] is None                                                  # IA caida: degrada
    assert s["exploratoria_va_al_laboratorio"]["calidad_datos"]["tier"] == "exploratoria"                       # rama exploratoria (laboratorio, no tablas publicas)
