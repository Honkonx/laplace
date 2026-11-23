"""MD-12, MD-17 y MD-7: transparencia pública con intervalos. Oráculos calculados a mano, no con la misma función."""
from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient

from backend.api.models.predicciones import PronosticoExperimental
from backend.api.services import informe_semanal as inf, transparencia as tr


def test_wilson_coincide_con_el_valor_conocido_de_8_de_10():
    lo, hi = tr.wilson(8, 10)   # valor de referencia de la fórmula de Wilson para 8/10 y z 1,96
    assert lo == pytest.approx(0.4902, abs=2e-3) and hi == pytest.approx(0.9433, abs=2e-3)
    assert tr.wilson(0, 0) is None
    assert tr.wilson(0, 20)[0] == 0.0 and tr.wilson(20, 20)[1] == 1.0


def test_ic_media_a_mano_y_sin_casos_suficientes():
    v = [1.0, 2.0, 3.0, 4.0, 5.0]
    error = math.sqrt(2.5) / math.sqrt(5)   # desviación muestral de 1..5 = sqrt(2,5)
    lo, hi = tr.ic_media(v)
    assert lo == pytest.approx(3 - 1.96 * error, abs=1e-4) and hi == pytest.approx(3 + 1.96 * error, abs=1e-4)
    assert tr.ic_media([1.0, 2.0]) is None


def test_curva_riesgo_cobertura_a_mano():
    # 4 casos: confianza .8 acierta, .6 acierta, .5 falla, .4 falla
    casos = [((0.8, 0.1, 0.1), 0), ((0.2, 0.6, 0.2), 1), ((0.5, 0.3, 0.2), 1), ((0.4, 0.35, 0.25), 2)]
    c = {x["cobertura"]: x for x in tr.curva_riesgo_cobertura(casos)}
    assert c[0.25]["n"] == 1 and c[0.25]["acierto"] == 1.0 and c[0.25]["confianza_minima"] == 0.8
    assert c[0.5]["n"] == 2 and c[0.5]["acierto"] == 1.0
    assert c[1.0]["n"] == 4 and c[1.0]["acierto"] == 0.5
    assert c[1.0]["ic95_acierto"][0] < 0.5 < c[1.0]["ic95_acierto"][1]
    assert tr.curva_riesgo_cobertura([]) == []


def test_rango_plausible_no_se_inventa_con_pocos_casos():
    r = tr.rango_plausible([((0.5, 0.3, 0.2), 0)] * 10)
    assert r["disponible"] is False and "faltan casos" in r["motivo"]


def test_rango_plausible_con_casos_mide_cobertura_y_tamano():
    casos = [((0.5, 0.3, 0.2), 0), ((0.2, 0.3, 0.5), 2), ((0.4, 0.4, 0.2), 1), ((0.6, 0.2, 0.2), 0)] * 15   # 60 casos
    r = tr.rango_plausible(casos)
    assert r["disponible"] is True and r["n_calibracion"] == 30 and r["n_prueba"] == 30
    assert 0.0 <= r["cobertura_medida"] <= 1.0 and 1.0 <= r["tamano_medio"] <= 3.0


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    yield s
    s.close()


def _fila(db, i, probs, gl, gv, variante=inf.VARIANTE_PRINCIPAL):
    db.add(PronosticoExperimental(experimento_codigo="e", partido_id=f"P{i}", fecha_partido=f"2026-11-{1 + i % 28:02d}", liga="Chile", local="A", visitante="B", fuente="t", variante=variante,
                                  corte_datos_en="2026-11-01T00:00:00", prob_local=probs[0], prob_empate=probs[1], prob_visitante=probs[2], goles_local_real=gl, goles_visitante_real=gv, creado_en="2026-11-01T00:00:00"))


def test_sin_pronosticos_cerrados_dice_que_no_hay_nada_que_medir(db):
    r = tr.calcular(db)
    assert r["n"] == 0 and r["confiable"] is False and "no hay nada que medir" in r["advertencia"] and r["curva_riesgo_cobertura"] == []
    assert r["mercado"]["disponible"] is False


def test_de_punta_a_punta_con_pocos_casos_trae_advertencia_e_intervalos(db):
    for i in range(12):
        _fila(db, i, (0.6, 0.25, 0.15), 2, 0) if i % 3 else _fila(db, i, (0.6, 0.25, 0.15), 0, 1)
    _fila(db, 99, (0.3, 0.3, 0.4), 1, 0, variante="otra")   # otra variante: no cuenta
    db.commit()
    r = tr.calcular(db)
    assert r["n"] == 12 and r["confiable"] is False and "Muestra pequeña (12 de 100)" in r["advertencia"]
    assert r["acierto"] == pytest.approx(8 / 12, abs=1e-4) and r["ic95_acierto"][0] < r["acierto"] < r["ic95_acierto"][1]
    esperado_ll = (8 * -math.log(0.6) + 4 * -math.log(0.15)) / 12   # 8 victorias locales (0,6) y 4 visitantes (0,15)
    assert r["log_loss"]["valor"] == pytest.approx(esperado_ll, abs=1e-4) and r["log_loss"]["ic95"] is not None
    assert r["rango_plausible"]["disponible"] is False and len(r["curva_riesgo_cobertura"]) == 4


def test_el_endpoint_es_publico_y_devuelve_lo_mismo(db, monkeypatch):
    from backend.api.db.session import get_db
    from backend.api.main import app

    _fila(db, 1, (0.5, 0.3, 0.2), 1, 0)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    try:
        r = TestClient(app).get("/api/v1/track-record/transparencia")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 200 and r.json()["n"] == 1 and r.json()["mercado"]["disponible"] is False
