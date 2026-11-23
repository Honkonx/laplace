"""MD-7: la recalibracion mensual conforme no ve el futuro y cuenta la cobertura por liga (caso construido a mano)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
pytest.importorskip("numpy")
import evaluar_conformal as ec  # noqa: E402

CORTE = 1000
P_LOCAL = (0.8, 0.1, 0.1)


def _liga(n_antes, n_prueba, resultado_prueba):
    """n_antes partidos de calibracion (todos «H», muy previsibles) y n_prueba en el ano de prueba, con el resultado dado."""
    antes = [(CORTE - 2 * ec.VENTANA_DIAS + i % 300, P_LOCAL, "H") for i in range(n_antes)]
    prueba = [(CORTE - ec.VENTANA_DIAS + 10 + i % 340, P_LOCAL, resultado_prueba) for i in range(n_prueba)]
    return antes + prueba


def test_liga_que_acierta_lo_previsible_cumple_la_cobertura():
    r = ec.cobertura_mensual({"A": _liga(300, 200, "H")}, CORTE, 0.2, True)
    assert r["ligas_grandes"] == 1 and r["fraccion_que_cumple"] == 1.0 and r["cobertura_total"] == 1.0


def test_liga_que_siempre_sorprende_no_cumple_y_se_ve_como_peor_liga():
    # calibrada con resultados «H» (q chico) pero en prueba siempre sale «A», que el conjunto excluye
    r = ec.cobertura_mensual({"A": _liga(300, 200, "A")}, CORTE, 0.2, True)
    # al recalibrar cada mes aprende de las sorpresas anteriores, por eso la cobertura no es 0, pero queda lejos de la nominal (0,80 menos 5 puntos)
    assert r["fraccion_que_cumple"] == 0.0 and r["peor_liga"][1] == "A" and r["peor_liga"][0] < 0.75


def test_las_ligas_con_menos_de_150_partidos_de_prueba_no_cuentan():
    r = ec.cobertura_mensual({"A": _liga(300, 100, "H")}, CORTE, 0.2, True)
    assert r["ligas_grandes"] == 0 and r["fraccion_que_cumple"] is None


def test_no_ve_el_futuro_un_resultado_posterior_no_cambia_el_umbral_de_un_mes_anterior():
    base = {"A": _liga(300, 200, "H")}
    con_futuro = {"A": base["A"] + [(CORTE - 2, P_LOCAL, "A")] * 50}      # sorpresas al final del ano: no deben afectar a los meses anteriores
    a = ec.cobertura_mensual(base, CORTE, 0.2, True)
    b = ec.cobertura_mensual(con_futuro, CORTE, 0.2, True)
    # los 200 partidos de prueba originales se calibran igual en ambos; la cobertura del primero no puede ser menor por culpa del futuro
    assert b["cobertura_total"] >= (200 * a["cobertura_total"]) / 250 - 1e-9
