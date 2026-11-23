"""MP-7, MP-8, MD-10: los calculadores de variables extra no ven el futuro y dan lo que dice su definicion (valores calculados a mano)."""
from __future__ import annotations

import math

import pytest

from backend.api.ml.laplace import extras_experimentales as ex


def _p(dia, local, visita, gl=1, gv=0):
    return {"dia": dia, "local": local, "visitante": visita, "gl": gl, "gv": gv}


def test_descanso_sin_historia_vale_el_tope_y_la_diferencia_es_cero():
    c = ex.DescansoCongestion()
    assert c.antes(_p(100, "A", "B")) == [0.0, 0.0]


def test_descanso_y_congestion_con_fechas_conocidas():
    c = ex.DescansoCongestion()
    for p in (_p(90, "A", "X"), _p(95, "A", "Y"), _p(99, "B", "Z")):     # A jugo 90 y 95; B jugo 99
        c.despues(p)
    a, b = c._de("A", 100), c._de("B", 100)
    assert a == (5.0, 2.0) and b == (1.0, 1.0)                           # descanso en dias; partidos en los 14 dias previos
    assert c.antes(_p(100, "A", "B")) == [pytest.approx((5 - 1) / 14), pytest.approx((2 - 1) / 4)]


def test_la_congestion_tiene_tope_y_el_descanso_tambien():
    c = ex.DescansoCongestion()
    for d in range(80, 99, 2):
        c.despues(_p(d, "A", f"R{d}"))
    assert c._de("A", 100)[1] == ex.TOPE_CONGESTION
    assert c._de("Nuevo", 100)[0] == ex.TOPE_DESCANSO


def test_no_ve_el_futuro_un_partido_posterior_no_cambia_lo_que_se_calculo_antes():
    c = ex.DescansoCongestion()
    c.despues(_p(50, "A", "B"))
    antes = c.antes(_p(60, "A", "B"))
    assert c._de("A", 60) == (10.0, 1.0)
    c.despues(_p(200, "A", "B"))                                         # un partido de «el futuro» llega despues
    assert c.antes(_p(60, "A", "B")) == antes                            # para el dia 60 solo cuentan los partidos anteriores a esa fecha
    assert c._de("A", 60) == (10.0, 1.0)


def test_localia_contraida_oraculo_y_contraccion_hacia_la_liga():
    c = ex.LocaliaContraida(k=10)
    c.despues(_p(1, "A", "B", 3, 0))                                     # media de la liga antes: 0 -> desviacion del local +3; del visitante B fuera: 0 - 3 = -3
    assert c.antes(_p(2, "A", "B")) == [pytest.approx(3 / (1 + 10)), pytest.approx(-3 / (1 + 10))]
    assert c.antes(_p(2, "C", "B")) == [0.0, pytest.approx(-3 / (1 + 10))]


def test_con_muchos_partidos_la_contraccion_se_aleja_del_cero_pero_no_pasa_de_la_desviacion_media():
    c = ex.LocaliaContraida(k=10)
    for i in range(200):
        c.despues(_p(i, "A", f"R{i % 5}", 3, 0))
    h = c.antes(_p(300, "A", "R0"))[0]
    assert 0 < h < 3.0


def test_pi_ratings_oraculo_de_un_partido():
    c = ex.PiRatings()
    assert c.esperada("A", "B") == 0.0
    c.despues(_p(1, "A", "B", 2, 0))                                     # error = 2 - 0 = 2
    psi = ex.C_PI * math.log10(1 + 2)
    assert c.casa["A"] == pytest.approx(psi * ex.LAMBDA_PI)
    assert c.fuera["B"] == pytest.approx(-psi * ex.LAMBDA_PI)
    assert c.fuera["A"] == pytest.approx(psi * ex.LAMBDA_PI * ex.GAMMA_PI)
    assert c.esperada("A", "B") > 0                                      # tras ganar bien en casa, se espera mas diferencia a su favor


def test_pi_ratings_la_derrota_inesperada_baja_al_local():
    c = ex.PiRatings()
    c.despues(_p(1, "A", "B", 0, 3))
    assert c.casa["A"] < 0 and c.fuera["B"] > 0


def test_el_catalogo_trae_los_tres_calculadores_con_su_numero_de_variables():
    assert {n: k.n_variables for n, k in ex.CALCULADORES.items()} == {
        "descanso_congestion": 2, "localia_contraida": 2, "pi_ratings": 1, "xg_propio": 1, "glicko_incertidumbre": 2, "kalman_ataque_defensa": 1}
    for k in ex.CALCULADORES.values():
        assert len(k().antes(_p(1, "A", "B"))) == k.n_variables
