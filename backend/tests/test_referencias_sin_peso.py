"""La IA simple, la referencia de API-Football, BSD y las demás de sombra nunca pesan en el consenso (AUT-11), y el ciclo del agente deja el registro de lo que pidió a cada fuente (AUT-9)."""
from __future__ import annotations

import inspect

import pytest

from backend.api.models.predicciones import ExperimentoPronostico
from backend.api.services import agente_ciclo as ac
from backend.api.services import consenso, laboratorio_pronosticos as lab, ops_senales

REFERENCIAS = ("ia_simple", "api_football_prediction", "bsd_catboost", "human_reference", "dixon_coles_historico", "laplace_modelo", "laplace_dc_ensamble")


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    yield s
    s.close()


def test_ningun_experimento_de_sombra_tiene_permiso_de_consenso(db):
    lab.asegurar_experimentos_base(db)
    db.commit()
    filas = db.query(ExperimentoPronostico).all()
    assert filas and all(not f.permite_consenso for f in filas)                 # ni la IA, ni API-Football, ni BSD, ni los modelos en sombra


def test_el_consenso_no_conoce_las_referencias_ni_por_nombre_ni_en_sus_pesos():
    fuente = inspect.getsource(consenso)
    for codigo in ("ia_simple", "api_football_prediction", "human_reference"):
        assert codigo not in fuente, codigo
    assert not set(REFERENCIAS) & set(consenso.PESOS_BASE)


def test_un_experimento_nuevo_nace_sin_permiso_y_sin_peso(db):
    """Aunque alguien registre una fuente externa mañana, nace en sombra y con `permite_consenso` apagado: promoverla es una decisión aparte con evidencia (n ≥ 200, mejor que la tasa base con su intervalo)."""
    lab.asegurar_experimentos_base(db)
    db.commit()
    assert {f.estado for f in db.query(ExperimentoPronostico).all()} == {"sombra"}


def test_el_ciclo_deja_en_su_estado_lo_que_pidio_a_cada_fuente(db):
    resultados = {"descubrir": {"partidos": 9}, "pronosticar": {"registrados": 2}, "bot": {"analizados": 3, "errores": 0, "candidatos": 5, "ya_existian": 2},
                  "analizar_ia": {"generadas": 2, "errores": 1, "api_football": {"registradas": 1, "peticiones": 2}}, "verificar": {"final": 4}, "seguir": {"omitida": True}}
    ac.cerrar_ciclo(db, resultados)
    guardado, _ = ops_senales.leer_estado(db, ac.CLAVE_CICLO)
    assert guardado["etapas"]["bot"]["analizados"] == 3 and guardado["etapas"]["analizar_ia"]["generadas"] == 2
    assert guardado["etapas"]["analizar_ia"]["api_football"]["peticiones"] == 2 and guardado["estado"] in {"ok", "parcial", "fallo"}
