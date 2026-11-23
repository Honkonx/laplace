"""MD-8: la mezcla logarítmica se calcula bien y aprende a favorecer al módulo informativo (oráculo calculado aparte, semilla fija)."""
from __future__ import annotations

import pytest

# numpy y scipy son opcionales (`--con-ml`): sin ellos la prueba se omite en vez de romper la colección (hallado en la prueba larga en WSL)
np = pytest.importorskip("numpy")
pytest.importorskip("scipy")

from backend.api.ml import pooling_logaritmico as pl  # noqa: E402


def test_con_un_solo_modulo_y_peso_uno_devuelve_ese_modulo():
    X = np.array([[[0.5, 0.3, 0.2]], [[0.1, 0.2, 0.7]]])
    M = np.ones((2, 1), dtype=bool)
    np.testing.assert_allclose(pl.mezcla_logaritmica(X, M, np.array([1.0])), X[:, 0], atol=1e-12)


def test_oraculo_media_geometrica_de_dos_modulos():
    a, b = np.array([0.6, 0.3, 0.1]), np.array([0.2, 0.3, 0.5])
    X = np.stack([a, b])[None]
    M = np.ones((1, 2), dtype=bool)
    esperado = np.sqrt(a * b)
    esperado = esperado / esperado.sum()                       # calculado aparte: media geométrica con pesos 1/2
    np.testing.assert_allclose(pl.mezcla_logaritmica(X, M, np.array([0.5, 0.5]))[0], esperado, atol=1e-12)


def test_un_modulo_ausente_no_aporta():
    X = np.array([[[0.6, 0.3, 0.1], [0.0, 0.0, 0.0]]])
    M = np.array([[True, False]])
    np.testing.assert_allclose(pl.mezcla_logaritmica(X, M, np.array([1.0, 5.0]))[0], [0.6, 0.3, 0.1], atol=1e-12)


def test_la_mezcla_lineal_renormaliza_entre_los_presentes():
    X = np.array([[[0.6, 0.3, 0.1], [0.0, 0.0, 0.0]]])
    M = np.array([[True, False]])
    np.testing.assert_allclose(pl.mezcla_lineal(X, M, np.array([0.2, 0.8]))[0], [0.6, 0.3, 0.1], atol=1e-12)


def test_aprende_a_dar_mas_peso_al_modulo_que_conoce_el_resultado():
    rng = np.random.default_rng(7)
    n = 4000
    y = rng.integers(0, 3, size=n)
    util = np.full((n, 3), 0.15)
    util[np.arange(n), y] = 0.70                               # informativo: casi siempre acierta
    ruido = rng.dirichlet(np.ones(3), size=n)                  # sin información
    X = np.stack([util, ruido], axis=1)
    M = np.ones((n, 2), dtype=bool)
    r = pl.aprender_pesos_log(X, M, y, semilla=1)
    assert r["pesos"][0] > 5 * r["pesos"][1]
    assert r["log_loss_dev"] < np.log(3)                       # mejor que la tasa uniforme
