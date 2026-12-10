"""Los CHECK de integridad existen en la base construida con las migraciones reales y rechazan lo imposible (migración b0c1d2e3f4a5)."""
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.api.models.partidos import ResultadoPartido


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    yield s
    s.close()


def _resultado(**campos):
    base = dict(fixture_id="F1", ganador="local", goles_local=1, goles_visitante=0, actualizado_en="2026-12-09T00:00:00")
    base.update(campos)
    return ResultadoPartido(**base)


@pytest.mark.parametrize("campos", [{"goles_local": -1}, {"goles_visitante": -2}, {"ganador": "gana_el_local"}])
def test_resultados_rechaza_goles_negativos_y_ganador_invalido(db, campos):
    db.add(_resultado(**campos))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_resultados_acepta_lo_valido_y_los_nulos(db):
    db.add_all([_resultado(fixture_id="A"), _resultado(fixture_id="B", ganador=None, goles_local=None, goles_visitante=None)])
    db.commit()
    assert db.query(ResultadoPartido).count() == 2


@pytest.mark.parametrize("columna,valor", [("prob_local", 1.2), ("prob_empate", -0.1), ("prob_visitante", 2.0), ("goles_local_real", -1)])
def test_pronosticos_experimentales_rechaza_probabilidades_fuera_de_rango(db, columna, valor):
    campos = {"experimento_codigo": "x", "partido_id": "P", "fecha_partido": "2026-12-09", "local": "A", "visitante": "B", "fuente": "t",
              "variante": "v", "corte_datos_en": "2026-12-09T10:00:00Z", "datos_json": "{}", "prob_local": 0.4, "prob_empate": 0.3,
              "prob_visitante": 0.3, "creado_en": "2026-12-09 10:00:00"}
    campos[columna] = valor
    columnas = ", ".join(campos)
    marcas = ", ".join(f":{c}" for c in campos)
    with pytest.raises(IntegrityError):
        db.execute(text(f"INSERT INTO pronosticos_experimentales ({columnas}) VALUES ({marcas})"), campos)
        db.commit()
    db.rollback()
