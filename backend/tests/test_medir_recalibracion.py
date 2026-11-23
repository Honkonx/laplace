"""Las correcciones de `medir_recalibracion.py` (plan 15, CP-3): solo se MIDEN, así que lo que importa es que sean probabilidades válidas y que hagan lo que dicen."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("medir_recalibracion", RAIZ / "backend" / "scripts" / "medir_recalibracion.py")
mr = importlib.util.module_from_spec(_spec)
sys.modules["medir_recalibracion"] = mr
_spec.loader.exec_module(mr)

PROBS = [(0.70, 0.20, 0.10), (0.45, 0.30, 0.25), (0.33, 0.34, 0.33), (0.10, 0.15, 0.75), (0.62, 0.20, 0.18)]


@pytest.mark.parametrize("p", PROBS)
def test_la_temperatura_uno_no_cambia_nada_y_cualquier_T_suma_uno(p):
    assert mr.temperatura(p, 1.0) == pytest.approx(p)
    for T in (0.8, 1.11, 1.5):
        q = mr.temperatura(p, T)
        assert sum(q) == pytest.approx(1.0) and all(0 < x < 1 for x in q)


def test_una_temperatura_mayor_que_uno_aplana_y_una_menor_afila():
    p = (0.70, 0.20, 0.10)
    assert mr.temperatura(p, 1.5)[0] < p[0] < mr.temperatura(p, 0.8)[0]


@pytest.mark.parametrize("p", PROBS)
def test_la_correccion_de_la_banda_alta_solo_toca_los_picks_desde_0_60_y_suma_uno(p):
    q = mr.alta(p, -0.35, 1.192)
    assert sum(q) == pytest.approx(1.0)
    if max(p) < mr.UMBRAL_ALTA:
        assert q == tuple(p)                         # fuera de la banda no se toca
    else:
        assert q != tuple(p) and max(range(3), key=lambda k: q[k]) == max(range(3), key=lambda k: p[k])    # el pick no cambia, solo su confianza


def test_ajustar_la_temperatura_recupera_una_sobreconfianza_conocida():
    """Datos fabricados con probabilidades demasiado extremas: la temperatura ajustada tiene que ser > 1."""
    import random
    rng = random.Random(7)
    casos = []
    for _ in range(3000):
        real = (0.50, 0.28, 0.22)                    # la frecuencia verdadera
        dicho = mr.temperatura(real, 0.7)            # el modelo la afila de más
        r = rng.choices(mr.R, weights=real)[0]
        casos.append({"p": dicho, "resultado": r})
    assert mr.ajustar_temperatura(casos) > 1.2
