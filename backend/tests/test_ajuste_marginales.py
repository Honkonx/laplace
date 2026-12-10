import math

import pytest

from backend.api.ml import ajuste_marginales as aj


def _poisson(lh, la, n=10):
    def pmf(l):
        p = [math.exp(-l)]
        for k in range(1, n + 1):
            p.append(p[-1] * l / k)
        return p
    a, b = pmf(lh), pmf(la)
    return [[x * y for y in b] for x in a]


def test_el_1x2_ajustado_coincide_con_el_objetivo_y_suma_uno():
    r = aj.ajustar_a_1x2(_poisson(1.4, 1.1), (0.55, 0.25, 0.20))
    assert aj.p1x2(r) == pytest.approx((0.55, 0.25, 0.20), abs=1e-9)
    assert sum(map(sum, r)) == pytest.approx(1.0)


def test_conserva_la_forma_dentro_de_cada_bloque():
    m = aj.normalizar(_poisson(1.4, 1.1))
    r = aj.ajustar_a_1x2(m, (0.55, 0.25, 0.20))
    assert r[1][0] / r[2][0] == pytest.approx(m[1][0] / m[2][0])       # dos celdas del mismo bloque (local gana) guardan su razón
    assert r[0][0] / r[1][1] == pytest.approx(m[0][0] / m[1][1])       # empates 0-0 y 1-1


def test_un_objetivo_igual_a_lo_que_ya_dice_la_matriz_no_la_cambia():
    m = aj.normalizar(_poisson(1.3, 1.3))
    r = aj.ajustar_a_1x2(m, aj.p1x2(m))
    assert max(abs(a - b) for fa, fb in zip(r, m) for a, b in zip(fa, fb)) < 1e-12


def test_dos_marginales_a_la_vez():
    r = aj.ajustar_a_1x2_y_mas_de(_poisson(1.4, 1.1), (0.5, 0.28, 0.22), p_mas=0.55)
    assert aj.p1x2(r) == pytest.approx((0.5, 0.28, 0.22), abs=1e-7)
    assert aj.mas_de(r) == pytest.approx(0.55, abs=1e-7)


def test_entradas_invalidas():
    with pytest.raises(ValueError):
        aj.ajustar_a_1x2(_poisson(1.4, 1.1), (0.5, 0.5, 0.5))
    with pytest.raises(ValueError):
        aj.ajustar_a_1x2_y_mas_de(_poisson(1.4, 1.1), (0.5, 0.3, 0.2), p_mas=1.0)
