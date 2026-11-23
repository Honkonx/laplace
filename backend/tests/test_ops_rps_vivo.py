"""MD-13: la alerta del RPS en vivo contra el histórico (señal de `ops_senales`, regla de `ops_coordinador`)."""
from __future__ import annotations

import pytest

from backend.api.models.ml_modelo import MlEvaluacion, MlModelo
from backend.api.services import ops_coordinador as oc, ops_senales


def _senales(rv):
    return {"latido": {"ok": True, "edad_s": 1}, "trabajos": [], "verificacion": {"atrasadas": 0}, "cuotas": {}, "fuentes": [], "breakers": {}, "ia": {"fuera": {}},
            "modelo": {"cadena": {"ok": True}, "deriva": {"alarma": False}, "rps_vivo": rv}, "recursos": {"disco_libre_gb": 200}}


def test_con_pocos_casos_no_alarma_aunque_el_rps_sea_peor():
    r = ops_senales.comparar_rps(40, 0.30, 0.20, umbral=0.03, n_min=100)
    assert r["alarma"] is False and r["motivo"] == "muestra insuficiente"


def test_peor_que_el_historico_por_encima_del_umbral_alarma():
    r = ops_senales.comparar_rps(150, 0.236, 0.200, umbral=0.03, n_min=100)
    assert r["alarma"] is True and r["diferencia"] == pytest.approx(0.036)


def test_dentro_del_umbral_o_mejor_que_el_historico_no_alarma():
    assert ops_senales.comparar_rps(150, 0.215, 0.200, umbral=0.03, n_min=100)["alarma"] is False
    assert ops_senales.comparar_rps(150, 0.150, 0.200, umbral=0.03, n_min=100)["alarma"] is False   # menor RPS es mejor


def test_sin_evaluacion_en_vivo_o_sin_historica_no_alarma():
    assert ops_senales.comparar_rps(0, None, None)["alarma"] is False
    assert ops_senales.comparar_rps(500, 0.30, None)["alarma"] is False


def test_el_coordinador_abre_un_aviso_solo_cuando_hay_alarma():
    sin = oc.evaluar(_senales({"alarma": False, "n": 150}))
    con = oc.evaluar(_senales({"alarma": True, "n": 150, "rps_vivo": 0.236, "rps_historico": 0.2, "diferencia": 0.036}))
    assert "modelo_rps_vivo" not in {h.clave for h in sin}
    hallazgo = {h.clave: h for h in con}["modelo_rps_vivo"]
    assert hallazgo.nivel == "aviso" and "0.236" in hallazgo.detalle and "150" in hallazgo.detalle


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    yield s
    s.close()


def _modelo_con_evaluaciones(db, n_vivo, rps_vivo):
    m = MlModelo(nombre="m", version="v1", familia="x", tarea="1x2", estado="activo", creado_en="2026-11-17T00:00:00")
    db.add(m)
    db.flush()
    for origen, n, rps in (("historica", 40000, 0.200), ("vivo", n_vivo, rps_vivo)):
        db.add(MlEvaluacion(modelo_id=m.id, n=n, rps=rps, log_loss=1.0, brier=0.6, origen=origen, creada_en="2026-11-17T00:00:00"))
    db.commit()


def test_de_punta_a_punta_sobre_la_base_migrada_sin_modelo_la_senal_es_neutra(db):
    assert ops_senales.revisar_modelo(db)["rps_vivo"]["alarma"] is False


def test_de_punta_a_punta_con_evaluaciones_guardadas_alarma_si_el_vivo_empeora(db):
    _modelo_con_evaluaciones(db, 150, 0.240)
    r = ops_senales.revisar_modelo(db)["rps_vivo"]
    assert r["alarma"] is True and r["n"] == 150 and r["diferencia"] == pytest.approx(0.04)


def test_de_punta_a_punta_con_evaluaciones_guardadas_no_alarma_si_el_vivo_es_parecido(db):
    _modelo_con_evaluaciones(db, 150, 0.205)
    assert ops_senales.revisar_modelo(db)["rps_vivo"]["alarma"] is False
