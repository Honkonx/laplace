"""MD-9: el Hedge con el mercado como ancla (oraculos calculados a mano)."""
from __future__ import annotations

import math

import pytest

from backend.api.ml.hedge_adaptativo import HedgeAdaptativo

BUENO, MALO = (0.8, 0.1, 0.1), (0.1, 0.1, 0.8)


def test_sin_resultados_los_pesos_son_los_de_partida_normalizados():
    h = HedgeAdaptativo({"odds": 0.7, "historico": 0.3})
    assert h.pesos(["odds", "historico"]) == pytest.approx({"odds": 0.7, "historico": 0.3})


def test_un_modulo_ausente_no_pesa_y_los_presentes_se_renormalizan():
    h = HedgeAdaptativo({"odds": 0.7, "historico": 0.2, "forma": 0.1})
    w = h.pesos(["historico", "forma"])
    assert set(w) == {"historico", "forma"} and sum(w.values()) == pytest.approx(1.0) and w["historico"] == pytest.approx(2 / 3)


def test_el_modulo_que_acierta_gana_peso_y_el_que_falla_lo_pierde():
    h = HedgeAdaptativo({"a": 0.5, "b": 0.5}, eta=0.5, ancla=0.0)
    for _ in range(10):
        h.actualizar({"a": BUENO, "b": MALO}, 0)          # gana el local: «a» lo dijo, «b» no
    w = h.pesos(["a", "b"])
    assert w["a"] > 0.9 and w["b"] < 0.1


def test_el_ancla_impide_que_el_mercado_desaparezca():
    h = HedgeAdaptativo({"odds": 0.7, "otro": 0.3}, eta=1.0, ancla=0.3)
    for _ in range(200):
        h.actualizar({"odds": MALO, "otro": BUENO}, 0)    # el mercado falla siempre
    assert h.pesos(["odds", "otro"])["odds"] >= 0.3 * 0.7 - 1e-9


def test_oraculo_de_un_paso_sin_ancla():
    h = HedgeAdaptativo({"a": 0.5, "b": 0.5}, eta=0.1, ancla=0.0)
    h.actualizar({"a": BUENO, "b": MALO}, 0)
    esperado_a = math.exp(-0.1 * -math.log(0.8))
    esperado_b = math.exp(-0.1 * -math.log(0.1))
    assert h.pesos(["a", "b"])["a"] == pytest.approx(esperado_a / (esperado_a + esperado_b))


def test_la_mezcla_es_una_distribucion_y_es_none_sin_modulos():
    h = HedgeAdaptativo({"a": 0.6, "b": 0.4})
    p = h.mezclar({"a": BUENO, "b": MALO})
    assert p is not None and sum(p) == pytest.approx(1.0)
    assert h.mezclar({}) is None


def test_si_domino_un_modulo_que_hoy_falta_los_presentes_siguen_pesando_sin_desbordar():
    h = HedgeAdaptativo({"odds": 0.7, "historico": 0.3}, eta=1.0, ancla=0.0)
    for _ in range(2000):
        h.actualizar({"odds": BUENO, "historico": MALO}, 0)   # «odds» gana durante muchos partidos: el log-peso de «historico» queda muy negativo
    w = h.pesos(["historico"])                                 # un partido sin cuotas
    assert w == pytest.approx({"historico": 1.0})
    assert h.mezclar({"historico": BUENO}) == pytest.approx(BUENO)
