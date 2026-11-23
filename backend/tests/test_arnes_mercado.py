"""El arnés de repetición compara el modelo con el MERCADO sin margen sobre los mismos partidos (plan F, `PASADO-5`).

Referencia: el cierre del mercado más afilado y el método de Shin (la misma que `evaluar_modelo_historico.py`). Sin cuotas el informe dice «sin cuotas» y no inventa nada."""
from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from backend.api.ml import mercado, metricas
from backend.api.ml.laplace import repeticion as rep, simulacion

PASO = 120


# ---------------------------------------------------------------- la probabilidad del mercado de un partido
def test_usa_el_cierre_mas_afilado_y_quita_el_margen():
    p = {"ci_pinnacle": (2.0, 3.5, 4.0), "ci_prom": (1.5, 4.0, 6.0), "ap_prom": (2.2, 3.3, 3.5)}
    r = rep.mercado_de_partido(p)
    assert r == pytest.approx(mercado.quitar_margen_shin(2.0, 3.5, 4.0)) and sum(r) == pytest.approx(1.0)


def test_sin_cierre_cae_a_la_siguiente_referencia_y_sin_nada_devuelve_none():
    assert rep.mercado_de_partido({"ap_prom": (2.2, 3.3, 3.5)}) == pytest.approx(mercado.quitar_margen_shin(2.2, 3.3, 3.5))
    assert rep.mercado_de_partido({"ci_pinnacle": None, "ap_prom": None}) is None
    assert rep.mercado_de_partido({"ci_pinnacle": (1.0, 3.5, 4.0)}) is None   # una cuota <= 1 no es válida: no se inventa


# ---------------------------------------------------------------- el informe, contra un cálculo a mano
def _caso(i: int, resultado: str, p, mercado_p, base=(0.45, 0.27, 0.28)):
    gl, gv = {"H": (2, 0), "D": (1, 1), "A": (0, 2)}[resultado]
    return {"partido_id": f"X{i}", "liga": "L", "dia": 700000 + 7 * i, "p": p, "lam_h": 1.4, "lam_a": 1.1, "base_h": 1.4, "base_a": 1.1, "tasa_base": base, "gl": gl, "gv": gv,
            "resultado": resultado, "sin_historia": False, "oraculo": None, "mercado": mercado_p}


CASOS = [
    _caso(0, "H", (0.50, 0.30, 0.20), (0.60, 0.25, 0.15)), _caso(1, "A", (0.40, 0.30, 0.30), (0.30, 0.25, 0.45)), _caso(2, "D", (0.33, 0.34, 0.33), (0.30, 0.40, 0.30)),
    _caso(3, "H", (0.55, 0.25, 0.20), (0.70, 0.20, 0.10)), _caso(4, "A", (0.30, 0.30, 0.40), (0.25, 0.25, 0.50)), _caso(5, "H", (0.45, 0.30, 0.25), (0.55, 0.25, 0.20)),
]


def test_el_exceso_de_log_loss_y_de_rps_sobre_el_mercado_coinciden_con_el_calculo_a_mano():
    m = rep.informe(CASOS, n_boot=50)["frente_al_mercado"]
    ll_modelo = sum(-math.log(c["p"]["HDA".index(c["resultado"])]) for c in CASOS) / len(CASOS)
    ll_mercado = sum(-math.log(c["mercado"]["HDA".index(c["resultado"])]) for c in CASOS) / len(CASOS)
    assert m["n_con_cuotas"] == 6 and m["de"] == 6
    assert m["log_loss_modelo"] == pytest.approx(ll_modelo, abs=1e-12) and m["log_loss_mercado"] == pytest.approx(ll_mercado, abs=1e-12)
    assert m["exceso_de_log_loss"] == pytest.approx(ll_modelo - ll_mercado, abs=1e-12)
    rps_dif = sum(metricas.rps(c["p"], c["resultado"]) - metricas.rps(c["mercado"], c["resultado"]) for c in CASOS) / len(CASOS)
    assert m["exceso_de_rps"] == pytest.approx(rps_dif, abs=1e-12)


def test_sin_cuotas_el_informe_dice_sin_cuotas_y_no_inventa():
    sin = [{**c, "mercado": None} for c in CASOS]
    m = rep.informe(sin, n_boot=50)["frente_al_mercado"]
    assert m == {"aviso": "sin cuotas", "n_con_cuotas": 0, "de": 6}


def test_con_cuotas_solo_en_algunos_partidos_compara_solo_esos():
    mixto = [c if i % 2 == 0 else {**c, "mercado": None} for i, c in enumerate(CASOS)]
    m = rep.informe(mixto, n_boot=50)["frente_al_mercado"]
    con = [c for c in mixto if c["mercado"]]
    esperado = sum(-math.log(c["p"]["HDA".index(c["resultado"])]) + math.log(c["mercado"]["HDA".index(c["resultado"])]) for c in con) / len(con)
    assert m["n_con_cuotas"] == 3 and m["de"] == 6 and m["exceso_de_log_loss"] == pytest.approx(esperado, abs=1e-12)


# ---------------------------------------------------------------- de punta a punta sobre una liga inventada (con las migraciones reales)
@pytest.fixture(scope="module")
def mundo():
    ps = simulacion.simular(1, n_equipos=10, temporadas=2)["partidos"]
    codigo = ps[0]["liga"]
    segunda = [p for p in ps if p["temporada"] == "S2"]
    desde = date.fromordinal(min(p["dia"] for p in segunda))
    return {"por_liga": {codigo: ps}, "codigo": codigo, "desde": desde, "hasta": desde + timedelta(days=14), "artefacto": rep.entrenar_sin_fuga({codigo: ps}, desde, [codigo])}


@pytest.fixture()
def fabrica(base_migrada):
    return base_migrada("head")


def _repetir(m, fabrica, **k):
    return rep.repetir(m["por_liga"], [m["codigo"]], m["desde"], m["hasta"], fabrica, paso_min=PASO, artefacto=m["artefacto"], n_boot=50, **k)


def test_de_punta_a_punta_el_informe_trae_el_mercado_y_coincide_con_un_calculo_independiente(mundo, fabrica):
    r = _repetir(mundo, fabrica)
    m = r["informe"]["frente_al_mercado"]
    assert m["n_con_cuotas"] == r["verificados"] == 15
    indice = {(p["dia"], p["local"], p["visitante"]): p for p in mundo["por_liga"][mundo["codigo"]]}
    programados, _ = rep.programar(mundo["por_liga"], [mundo["codigo"]], mundo["desde"], mundo["hasta"])
    por_id = {q.partido_id: q for q in programados}
    esperado = []
    for c in r["casos"]:
        q = por_id[c["partido_id"]]
        mk = mercado.quitar_margen_shin(*indice[(q.dia, q.local, q.visitante)]["ap_prom"])
        esperado.append(metricas.log_loss(c["p"], c["resultado"]) - metricas.log_loss(mk, c["resultado"]))
    assert m["exceso_de_log_loss"] == pytest.approx(sum(esperado) / len(esperado), abs=1e-9)


def test_de_punta_a_punta_sin_referencia_de_mercado_dice_sin_cuotas(mundo, fabrica):
    r = _repetir(mundo, fabrica, mercado_de=None)
    assert r["informe"]["frente_al_mercado"]["aviso"] == "sin cuotas"
