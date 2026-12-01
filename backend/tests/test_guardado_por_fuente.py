"""Lo que cada fuente deja guardado para poder auditarla y evaluarla después (AUT-3, primera parte): identidad del partido, versión del modelo o del prompt, corte de datos anterior al inicio,
la respuesta cruda cuando viene de fuera, las probabilidades y el hash de la entrada. Se prueba con las funciones reales de registro, no con filas armadas a mano."""
from __future__ import annotations

import pytest

from backend.api.models.predicciones import PronosticoExperimental
from backend.api.services import laboratorio_pronosticos as lab

COMUN = dict(partido_id="G1", fecha_partido="2999-01-01", local="Uno", visitante="Dos", liga="Liga", hora_kickoff="2999-01-01T20:00:00")


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    lab.asegurar_experimentos_base(s)
    s.commit()
    yield s
    s.close()


def _fila(db, variante):
    return db.query(PronosticoExperimental).filter_by(variante=variante, partido_id="G1").one()


def _comprobar_auditoria(f, esperar_cruda: bool):
    assert f.partido_id and f.fecha_partido and f.local and f.visitante                    # identidad del partido
    assert f.fuente and f.variante and (f.modelo_version or f.prompt_version)              # de dónde viene y con qué versión
    assert f.corte_datos_en and f.corte_datos_en < f.hora_kickoff                          # sellado antes del inicio
    assert f.creado_en and f.input_hash                                                    # cuándo se guardó y la huella de lo que entró
    assert f.datos_json                                                                    # el contexto con que se pronosticó
    if esperar_cruda:
        assert f.respuesta_cruda                                                           # lo que devolvió la fuente, tal cual
    if None not in (f.prob_local, f.prob_empate, f.prob_visitante):
        assert abs(f.prob_local + f.prob_empate + f.prob_visitante - 1) < 0.031            # probabilidades coherentes


def test_la_ia_simple_guarda_proveedor_modelo_prompt_y_respuesta_cruda(db):
    lab.registrar_ia_simple(db, **COMUN, proveedor="groq", modelo="openai/gpt-oss-120b", prompt_version="ia-scout-v1",
                            respuesta={"pick": "local", "prob_local": 0.45, "prob_empate": 0.3, "prob_visitante": 0.25, "marcador_probable": "1-0"}, respuesta_cruda='{"pick":"local"}')
    db.commit()
    f = _fila(db, "ia_simple")
    _comprobar_auditoria(f, esperar_cruda=True)
    assert f.fuente == "ia:groq" and f.prompt_version == "ia-scout-v1" and f.modelo_version == "openai/gpt-oss-120b"


def test_la_referencia_de_api_football_guarda_la_respuesta_entera(db):
    respuesta = {"predictions": {"winner": {"name": "Uno"}, "percent": {"home": "50%", "draw": "30%", "away": "20%"}}}
    lab.registrar_referencia_api_football(db, **{k: v for k, v in COMUN.items() if k != "hora_kickoff"}, hora_kickoff=COMUN["hora_kickoff"], respuesta=respuesta)
    db.commit()
    f = _fila(db, "api_football_prediction")
    _comprobar_auditoria(f, esperar_cruda=True)
    assert f.pick == "local" and f.fuente == "api-football"


def test_un_pronostico_sin_corte_anterior_al_inicio_no_se_guarda(db):
    with pytest.raises(ValueError, match="anterior al inicio"):
        lab.registrar_pronostico(db, experimento_codigo="ia_simple", partido_id="G2", fecha_partido="2999-01-01", local="A", visitante="B", fuente="ia:x", variante="ia_simple",
                                 corte_datos_en="2999-01-01T21:00:00", hora_kickoff="2999-01-01T20:00:00", pick="local", prob_local=0.4, prob_empate=0.3, prob_visitante=0.3)


def test_las_cuotas_se_guardan_junto_al_pronostico_cuando_se_conocian(db):
    lab.registrar_pronostico(db, experimento_codigo="dixon_coles_historico", partido_id="G1", fecha_partido="2999-01-01", local="Uno", visitante="Dos", fuente="laplace", variante="dixon_coles_historico",
                             corte_datos_en="2026-11-01T00:00:00", hora_kickoff="2999-01-01T20:00:00", pick="Local", prob_local=0.5, prob_empate=0.3, prob_visitante=0.2, cuotas=(2.0, 3.4, 3.8))
    db.commit()
    f = _fila(db, "dixon_coles_historico")
    assert (f.cuota_local, f.cuota_empate, f.cuota_visitante) == (2.0, 3.4, 3.8)
