import pytest

from backend.api.services import goles_ajustados as g

CUOTAS = (2.0, 3.4, 3.8)


def test_calcula_mercados_de_goles_coherentes():
    r = g.calcular(1.5, 1.1, CUOTAS)
    assert r["prob_mas_2_5"] + r["prob_menos_2_5"] == pytest.approx(1.0, abs=1e-3)
    assert 0 < r["prob_ambos_anotan"] < 1 and r["estimacion"] is True
    assert r["marcador_probable"].count("-") == 1


def test_un_favorito_fuerte_del_mercado_sube_la_probabilidad_de_su_marcador():
    parejo = g.calcular(1.3, 1.3, (2.6, 3.2, 2.9))
    favorito = g.calcular(1.3, 1.3, (1.3, 5.5, 9.0))                  # mismo λ, el mercado cree mucho más en el local
    assert favorito["marcador_probable"].split("-")[0] > favorito["marcador_probable"].split("-")[1]
    assert parejo != favorito


@pytest.mark.parametrize("lh,la,odds", [(None, 1.0, CUOTAS), (1.0, 0, CUOTAS), (1.0, 1.0, (None, 3.0, 3.0)), (1.0, 1.0, (0.9, 3.0, 3.0))])
def test_sin_datos_validos_devuelve_none(lh, la, odds):
    assert g.calcular(lh, la, odds) is None


def test_el_analisis_trae_el_campo_sin_cambiar_el_pick(monkeypatch):
    from backend.api.services import analisis_completo as ac

    r = {"modulos": {"poisson": {"lambda_local": 1.4, "lambda_visit": 1.0}}}
    d = {"odds_local": 2.0, "odds_empate": 3.4, "odds_visit": 3.8}
    assert ac._goles_ajustados(r, d)["estimacion"] is True
    assert ac._goles_ajustados(r, {}) is None
    assert ac._goles_ajustados({}, d) is None
