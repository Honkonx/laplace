"""MD-12b: el pronostico guarda las cuotas del momento y la transparencia compara con el mercado sin margen solo con >= 30 casos (datos sinteticos, base de las migraciones reales)."""
from __future__ import annotations

import math

import pytest
from sqlalchemy import inspect, text

from backend.api.models.predicciones import PronosticoExperimental
from backend.api.services import informe_semanal as inf
from backend.api.services import laboratorio_pronosticos as lab
from backend.api.services import transparencia

ANTERIOR = "e1a3c5e7a9b4"
COLUMNAS = {"cuota_local", "cuota_empate", "cuota_visitante"}


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    lab.asegurar_experimentos_base(s)
    s.commit()
    yield s
    s.close()


def _registrar(db, pid, cuotas=None, datos=None, prob=(0.6, 0.2, 0.2)):
    return lab.registrar_pronostico(db, experimento_codigo="laplace_modelo", partido_id=pid, fecha_partido="2026-11-18", local="A", visitante="B", fuente="t",
                                    variante=inf.VARIANTE_PRINCIPAL, corte_datos_en="2026-11-17T00:00:00", hora_kickoff="2026-11-18T21:00:00",
                                    prob_local=prob[0], prob_empate=prob[1], prob_visitante=prob[2], cuotas=cuotas, datos=datos)


def _con_resultado(db, fila, goles_local=2, goles_visitante=0):
    fila.goles_local_real, fila.goles_visitante_real, fila.resultado_real = goles_local, goles_visitante, "H"
    db.commit()


def test_la_migracion_agrega_las_tres_columnas_y_una_fila_anterior_sobrevive_con_cuotas_vacias(base_migrada, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine

    from backend.api.core.config import settings

    s = base_migrada(ANTERIOR)()
    assert COLUMNAS.isdisjoint({c["name"] for c in inspect(s.get_bind()).get_columns("pronosticos_experimentales")})
    s.execute(text("INSERT INTO pronosticos_experimentales (experimento_codigo, partido_id, fecha_partido, local, visitante, fuente, variante, corte_datos_en, datos_json, creado_en) "
                   "VALUES ('laplace_modelo', 'viejo', '2026-11-01', 'A', 'B', 't', 'laplace_modelo', '2026-10-31T00:00:00', '{}', '2026-10-31')"))
    s.commit()
    url = s.get_bind().url.render_as_string(hide_password=False).replace("%3D", "=")   # Alembic pasa la URL por configparser: un «%» rompe la interpolacion
    s.close()
    monkeypatch.setattr(settings, "DATABASE_URL", url)
    import logging

    estado = {n: lg.disabled for n, lg in logging.root.manager.loggerDict.items() if isinstance(lg, logging.Logger)}
    try:
        command.upgrade(Config("backend/api/alembic.ini"), "head")              # la misma base, ahora con la migracion nueva
    finally:
        for nombre, desactivado in estado.items():                              # Alembic desactiva los registros de log del proceso: se restauran para no afectar a otras pruebas
            logging.getLogger(nombre).disabled = desactivado
    motor = create_engine(url)
    try:
        assert COLUMNAS <= {c["name"] for c in inspect(motor).get_columns("pronosticos_experimentales")}
        with motor.connect() as con:
            fila = con.execute(text("SELECT partido_id, cuota_local, cuota_empate, cuota_visitante FROM pronosticos_experimentales")).one()
    finally:
        motor.dispose()
    assert tuple(fila) == ("viejo", None, None, None)


def test_se_guardan_las_cuotas_cuando_vienen_y_quedan_vacias_cuando_no(db):
    con = _registrar(db, "p1", cuotas=(1.8, 3.6, 4.5))
    sin = _registrar(db, "p2")
    db.commit()
    assert (con.cuota_local, con.cuota_empate, con.cuota_visitante) == (1.8, 3.6, 4.5)
    assert (sin.cuota_local, sin.cuota_empate, sin.cuota_visitante) == (None, None, None)


def test_una_cuota_fuera_de_rango_se_descarta_entera_y_las_del_snapshot_valen(db):
    mala = _registrar(db, "p3", cuotas=(0.5, 3.0, 9999.0))
    del_snapshot = _registrar(db, "p4", datos={"cuotas": [2.0, 3.3, 3.9]})
    db.commit()
    assert mala.cuota_local is None and mala.cuota_empate is None
    assert (del_snapshot.cuota_local, del_snapshot.cuota_empate, del_snapshot.cuota_visitante) == (2.0, 3.3, 3.9)


def test_sin_cuotas_el_mercado_dice_no_disponible_con_el_motivo(db):
    for i in range(3):
        _con_resultado(db, _registrar(db, f"s{i}"))
    m = transparencia.calcular(db)["mercado"]
    assert m["disponible"] is False and "cuotas" in m["motivo"] and m["n_con_cuotas"] == 0


def test_con_menos_de_30_casos_no_compara_y_dice_cuantos_hay(db):
    for i in range(12):
        _con_resultado(db, _registrar(db, f"m{i}", cuotas=(2.0, 4.0, 4.0)))
    m = transparencia.calcular(db)["mercado"]
    assert m["disponible"] is False and m["n_con_cuotas"] == 12 and "30" in m["motivo"]


def test_con_30_casos_compara_con_el_mercado_sin_margen_y_el_numero_es_el_del_oraculo(db):
    # resultado «H» en todos; modelo (0,6; 0,2; 0,2); cuotas 2,0 / 4,0 / 4,0 -> sin margen (0,5; 0,25; 0,25)
    for i in range(30):
        _con_resultado(db, _registrar(db, f"o{i}", cuotas=(2.0, 4.0, 4.0)))
    m = transparencia.calcular(db)["mercado"]
    assert m["disponible"] is True and m["n_con_cuotas"] == 30
    assert m["log_loss_modelo"] == pytest.approx(-math.log(0.6), abs=1e-5)
    assert m["log_loss_mercado"] == pytest.approx(-math.log(0.5), abs=1e-5)
    assert m["diferencia"]["valor"] == pytest.approx(math.log(0.5 / 0.6), abs=1e-5)


def test_la_comparacion_usa_solo_los_partidos_que_tienen_cuotas(db):
    for i in range(30):
        _con_resultado(db, _registrar(db, f"c{i}", cuotas=(2.0, 4.0, 4.0)))
    for i in range(5):
        _con_resultado(db, _registrar(db, f"n{i}", prob=(0.2, 0.2, 0.6)))        # sin cuotas y con un modelo muy distinto: no debe contaminar la comparacion
    m = transparencia.calcular(db)["mercado"]
    assert m["n_con_cuotas"] == 30 and m["log_loss_modelo"] == pytest.approx(-math.log(0.6), abs=1e-5)


def test_el_modelo_orm_declara_las_mismas_columnas_que_la_migracion():
    assert COLUMNAS <= {c.name for c in PronosticoExperimental.__table__.columns}
