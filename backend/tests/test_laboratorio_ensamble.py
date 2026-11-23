"""MJ-2: el ensamble Laplace + Dixon-Coles corre en sombra, solo con las dos observaciones ya congeladas, y nunca entra al consenso."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from backend.api.models.predicciones import ExperimentoPronostico, PronosticoExperimental
from backend.api.services import laboratorio_modelo_laplace as lml, laboratorio_pronosticos as lab

# El inicio del partido va SIEMPRE en el futuro: un instante fijo caduca (esta prueba falló el 2026-11-20 pasadas las 21:00 UTC, porque el corte usa el reloj real).
_INICIO = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
FECHA = _INICIO.strftime("%Y-%m-%d")
CORTE_PREVIO = (_INICIO - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S")
COMUN = dict(partido_id="E1", fecha_partido=FECHA, local="A", visitante="B", liga="Chile", hora_kickoff=_INICIO.strftime("%Y-%m-%dT%H:%M:%S"), datos={})


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    lab.asegurar_experimentos_base(s)
    s.commit()
    yield s
    s.close()


def _congelar(db, variante, probs, lam=(1.5, 1.0)):
    lab.registrar_pronostico(db, experimento_codigo=variante, partido_id="E1", fecha_partido=FECHA, local="A", visitante="B", fuente="t", variante=variante,
                             corte_datos_en=CORTE_PREVIO, pick="Local", prob_local=probs[0], prob_empate=probs[1], prob_visitante=probs[2],
                             goles_local_esperados=lam[0], goles_visitante_esperados=lam[1])
    db.commit()


def test_la_mezcla_lineal_es_a_mano_y_suma_uno():
    r = lml.mezclar_lineal((0.6, 0.2, 0.2), (0.4, 0.3, 0.3), 0.55)
    assert r == pytest.approx((0.55 * 0.6 + 0.45 * 0.4, 0.55 * 0.2 + 0.45 * 0.3, 0.55 * 0.2 + 0.45 * 0.3)) and sum(r) == pytest.approx(1.0)


def test_el_experimento_esta_en_sombra_y_no_permite_consenso(db):
    e = db.query(ExperimentoPronostico).filter_by(codigo="laplace_dc_ensamble").one()
    assert e.estado == "sombra" and e.permite_consenso == 0


def test_con_las_dos_observaciones_registra_la_mezcla_y_los_goles(db):
    _congelar(db, "laplace_modelo", (0.6, 0.2, 0.2), (2.0, 1.0))
    _congelar(db, "dixon_coles_historico", (0.4, 0.3, 0.3), (1.0, 1.0))
    lml.registrar_ensamble_laplace_dc(db, **COMUN)
    db.commit()
    f = db.query(PronosticoExperimental).filter_by(variante="laplace_dc_ensamble").one()
    assert f.prob_local == pytest.approx(0.55 * 0.6 + 0.45 * 0.4) and f.pick == "Local"
    assert f.goles_local_esperados == pytest.approx(0.55 * 2.0 + 0.45 * 1.0) and f.goles_visitante_esperados == pytest.approx(1.0)


def test_es_idempotente_y_no_duplica(db):
    _congelar(db, "laplace_modelo", (0.6, 0.2, 0.2))
    _congelar(db, "dixon_coles_historico", (0.4, 0.3, 0.3))
    for _ in range(3):
        lml.registrar_ensamble_laplace_dc(db, **COMUN)
        db.commit()
    assert db.query(PronosticoExperimental).filter_by(variante="laplace_dc_ensamble").count() == 1


@pytest.mark.parametrize("presentes", [("laplace_modelo",), ("dixon_coles_historico",), ()])
def test_sin_las_dos_observaciones_no_registra_nada(db, presentes):
    for v in presentes:
        _congelar(db, v, (0.5, 0.3, 0.2))
    lml.registrar_ensamble_laplace_dc(db, **COMUN)
    assert db.query(PronosticoExperimental).filter_by(variante="laplace_dc_ensamble").count() == 0


def test_un_fallo_del_ensamble_no_rompe_al_laboratorio(db, monkeypatch):
    def falla(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(lml, "registrar_ensamble_laplace_dc", falla)
    monkeypatch.setattr(lml, "_registrar_laplace_solo", lambda *a, **k: None)
    lml.registrar_modelo_laplace(db, **COMUN)   # no lanza
