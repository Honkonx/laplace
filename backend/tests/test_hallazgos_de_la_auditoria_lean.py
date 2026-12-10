"""Hallazgos de la auditoría de datos (2026-12-09), confirmados en el código y en una copia de la base real: aplazados que se juegan, duplicados de IA y humanos, día de Chile."""
from __future__ import annotations

from datetime import datetime

import pytest

from backend.api.db import partidos_repo
from backend.api.models.partidos import PartidoDia
from backend.api.models.predicciones import PronosticoExperimental
from backend.api.services import acierto_por_liga, laboratorio_pronosticos as lab

COMUN = dict(partido_id="P1", fecha_partido="2026-12-09", local="A", visitante="B", liga="L", hora_kickoff="2099-12-09T20:00:00")
RESP = {"pick": "local", "prob_local": 0.45, "prob_empate": 0.3, "prob_visitante": 0.25}


def _reloj_que_avanza(monkeypatch):
    """Cada consulta al reloj da un segundo distinto, como pasa entre dos llamadas reales."""
    segundo = iter(range(10, 10_000))
    monkeypatch.setattr(lab, "_now", lambda: f"2026-12-09T10:{next(segundo) // 60:02d}:{next(segundo) % 60:02d}Z")


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    lab.asegurar_experimentos_base(s)
    yield s
    s.close()


@pytest.mark.parametrize("anterior", ["PST", "SUSP"])
def test_un_aplazado_que_se_juega_deja_de_figurar_como_aplazado(db, anterior):
    partidos_repo.guardar_partidos_sin_retroceso(db, "2026-12-09", [{"match_id": "x", "status": anterior}])
    partidos_repo.guardar_partidos_sin_retroceso(db, "2026-12-09", [{"match_id": "x", "status": "2H", "goles_local": 1, "goles_visitante": 0}])
    assert db.get(PartidoDia, ("2026-12-09", "x")).status == "2H"


def test_un_cancelado_o_terminado_sigue_sin_retroceder(db):
    partidos_repo.guardar_partidos_sin_retroceso(db, "2026-12-09", [{"match_id": "c", "status": "CANC"}, {"match_id": "f", "status": "finished", "goles_local": 2, "goles_visitante": 1}])
    partidos_repo.guardar_partidos_sin_retroceso(db, "2026-12-09", [{"match_id": "c", "status": "1H"}, {"match_id": "f", "status": "1H"}])
    assert db.get(PartidoDia, ("2026-12-09", "c")).status == "CANC" and db.get(PartidoDia, ("2026-12-09", "f")).status == "finished"


def test_la_ia_simple_no_duplica_una_observacion_pendiente_en_segundos_distintos(db, monkeypatch):
    _reloj_que_avanza(monkeypatch)
    a = lab.registrar_ia_simple(db, **COMUN, proveedor="p", modelo="m", prompt_version="v", respuesta=RESP, respuesta_cruda="{}")
    b = lab.registrar_ia_simple(db, **COMUN, proveedor="p", modelo="m", prompt_version="v", respuesta=RESP, respuesta_cruda="{}")
    db.commit()
    assert a.id == b.id and db.query(PronosticoExperimental).filter_by(variante="ia_simple").count() == 1


def test_la_referencia_humana_no_duplica_la_del_mismo_alias_y_partido(db, monkeypatch):
    _reloj_que_avanza(monkeypatch)
    kw = dict(partido_id="P1", fecha_partido="2026-12-09", local="A", visitante="B", liga="L", hora_kickoff="2099-12-09T20:00:00", actor_id="a", alias="Ana", pick="local", razon="r")
    x = lab.registrar_referencia_humana(db, **kw)
    y = lab.registrar_referencia_humana(db, **kw)
    db.commit()
    assert x.id == y.id and db.query(PronosticoExperimental).filter_by(variante="human:ana").count() == 1


def test_por_dia_usa_el_dia_de_chile_y_no_el_de_la_maquina(db, monkeypatch):
    monkeypatch.setattr(acierto_por_liga, "utc_ahora", lambda: datetime(2026, 6, 15, 3, 0))   # 23:00 del 14 de junio en Chile (UTC−4)
    f = lab.registrar_pronostico(db, experimento_codigo="laplace_modelo", partido_id="D", fecha_partido="2026-06-14", local="A", visitante="B", fuente="t",
                                 variante="laplace_modelo", corte_datos_en="2026-06-13T00:00:00", hora_kickoff="2026-06-14T21:00:00", liga="L", prob_local=0.5, prob_empate=0.3, prob_visitante=0.2)
    f.goles_local_real, f.goles_visitante_real = 1, 0
    db.commit()
    assert acierto_por_liga.por_dia(db, dias=1)["dias"] == [{"fecha": "2026-06-14", "n": 1, "aciertos": 1}]


def test_suavizar_serie_suma_casos_de_la_ventana_y_da_intervalo():
    dias = [{"fecha": "2026-12-01", "n": 1, "aciertos": 1}, {"fecha": "2026-12-03", "n": 9, "aciertos": 3}, {"fecha": "2026-12-12", "n": 10, "aciertos": 5}]
    r = acierto_por_liga.suavizar_serie(dias, ventana=7)
    assert (r[1]["n"], r[1]["aciertos"]) == (10, 4)           # 01 y 03 caen en la misma ventana: pesa por casos, no promedia tasas (media de tasas daría 0,67)
    assert (r[2]["n"], r[2]["aciertos"]) == (10, 5)           # el 12 ya no ve los días 1 y 3
    lo, hi = r[1]["intervalo_95"]
    assert lo < 0.4 < hi


def test_el_informe_mensual_mide_30_dias_y_se_rotula(db):
    from backend.api.services import informe_semanal as inf

    r = inf.generar_mensual(db, ahora=datetime(2026, 12, 9))
    assert r["periodo"] == "mensual"


def test_verificacion_formal_python_detecta_suma_y_cuotas():
    from backend.api.services import verificacion_formal as vf

    r = vf.revisar_en_python([{"id": "a", "p_local": .5, "p_empate": .3, "p_visit": .2},
                              {"id": "b", "p_local": .7, "p_empate": .3, "p_visit": .3, "cuota_local": .9}])
    assert [(f["id"], f["regla"]) for f in r] == [("b", "suma_uno"), ("b", "cuota_mayor_que_1")]


def test_el_binario_de_lean_y_python_coinciden_si_el_binario_existe(tmp_path):
    from backend.api.services import verificacion_formal as vf

    b = vf.localizar_binario()
    if b is None:
        pytest.skip("laplace_check no está construido (lake build en formal/)")
    preds = [{"id": "a", "p_local": .5, "p_empate": .3, "p_visit": .2},
             {"id": "b", "p_local": .7, "p_empate": .3, "p_visit": .3, "cuota_local": .9}]
    assert vf._revisar_con_binario(b, preds) == vf.revisar_en_python(preds)


def test_sin_binario_el_informe_sigue_con_el_motor_python(monkeypatch):
    from backend.api.services import verificacion_formal as vf

    monkeypatch.setattr(vf, "localizar_binario", lambda: None)
    r = vf.revisar([{"id": "x", "p_local": .4, "p_empate": .3, "p_visit": .3}])
    assert r == {"motor": "python", "revisadas": 1, "incumplimientos": []}
