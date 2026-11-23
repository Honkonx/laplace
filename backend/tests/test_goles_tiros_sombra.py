"""GO-4: la variante `laplace_goles_tiros` solo existe en sombra, usa la misma formula que la medicion y nunca toca el consenso."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import medir_goles_con_tiros as medicion  # noqa: E402

from backend.api.ml.laplace import entrenamiento as ent  # noqa: E402
from backend.api.ml.laplace import goles, goles_tiros  # noqa: E402
from backend.api.models.predicciones import ExperimentoPronostico, PronosticoExperimental  # noqa: E402
from backend.api.services import laboratorio_modelo_laplace as lml  # noqa: E402
from backend.api.services import laboratorio_pronosticos as lab  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]


def test_la_mezcla_es_la_misma_formula_que_la_medicion():
    f = {"media": (1.4, 1.1), "base": (1.5, 1.0), "t": (1.7, 0.9), "a": (1.3, 1.2)}
    for lado in (0, 1):
        esperado = medicion._lam(f, lado, goles_tiros.PESO_TIROS, goles_tiros.PESO_PUERTA, goles_tiros.EXPONENTE)  # noqa: SLF001
        obtenido = goles_tiros.lambda_mezclada(f["base"][lado], f["t"][lado], f["a"][lado], f["media"][lado])
        assert obtenido == pytest.approx(esperado)


def test_oraculo_de_la_mezcla_geometrica():
    # pesos 0,5 y 0,2 -> 0,3 para la base; con las tres λ iguales a 1,5 la mezcla es 1,5
    assert goles_tiros.lambda_mezclada(1.5, 1.5, 1.5, 1.4) == pytest.approx(1.5)
    esperado = math.exp(0.3 * math.log(1.0) + 0.5 * math.log(2.0) + 0.2 * math.log(4.0))
    assert goles_tiros.lambda_mezclada(1.0, 2.0, 4.0, 1.4) == pytest.approx(goles.encoger(esperado, 1.4, 1.0))


def test_sin_tiros_suficientes_el_estado_no_da_lambdas():
    estado = ent.EstadoLiga(extras=("tiros",))
    assert goles_tiros.lambdas_de_estado(estado, "A", "B") is None


def test_con_tiros_el_estado_da_lambdas_positivas():
    estado = ent.EstadoLiga(extras=("tiros",))
    for i in range(80):
        estado.actualizar("A", "B", 2, 1, (14.0, 9.0, 6.0, 3.0))
        estado.actualizar("B", "A", 1, 1, (10.0, 11.0, 4.0, 4.0))
    r = goles_tiros.lambdas_de_estado(estado, "A", "B")
    assert r is not None and all(0.1 < x < 6 for x in r)


def test_se_registra_en_sombra_el_experimento_no_permite_consenso_y_el_consenso_no_lo_nombra(base_migrada):
    db = base_migrada("head")()
    lab.asegurar_experimentos_base(db)
    db.commit()
    lml.registrar_goles_tiros(db, partido_id="gt1", fecha_partido="2099-01-01", local="A", visitante="B", liga="X", hora_kickoff="2099-01-01T21:00:00", lam_local=1.7, lam_visitante=1.0)
    db.commit()
    fila = db.query(PronosticoExperimental).filter_by(partido_id="gt1", variante=goles_tiros.VARIANTE).one()
    assert fila.prob_local + fila.prob_empate + fila.prob_visitante == pytest.approx(1.0, abs=1e-6) and fila.goles_local_esperados == pytest.approx(1.7)
    assert db.query(ExperimentoPronostico).filter_by(codigo=goles_tiros.VARIANTE).one().permite_consenso == 0
    for archivo in ("consenso.py", "pronostico.py"):
        assert goles_tiros.VARIANTE not in (RAIZ / "backend" / "api" / "services" / archivo).read_text(encoding="utf-8")
    db.close()
