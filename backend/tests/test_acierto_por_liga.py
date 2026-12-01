"""UI-6: acierto por liga y calibracion publicos, agregados, con n e intervalo, con el origen rotulado y «sin datos» honesto (base de las migraciones reales, datos sinteticos)."""
from __future__ import annotations

import json
import math

import pytest

from backend.api.services import acierto_por_liga as srv
from backend.api.services import informe_semanal as inf
from backend.api.services import laboratorio_pronosticos as lab

ORIGEN_HIST = "histórico, prueba desde 2023-07 (modelo reentrenado solo con datos anteriores)"


@pytest.fixture()
def db(base_migrada, tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "RUTA_HISTORICO", tmp_path / "no_existe.json")
    s = base_migrada("head")()
    lab.asegurar_experimentos_base(s)
    s.commit()
    yield s
    s.close()


def _caso(db, pid, liga, prob, goles):
    f = lab.registrar_pronostico(db, experimento_codigo="laplace_modelo", partido_id=pid, fecha_partido="2026-11-18", local="A", visitante="B", fuente="t", variante=inf.VARIANTE_PRINCIPAL,
                                 corte_datos_en="2026-11-17T00:00:00", hora_kickoff="2026-11-18T21:00:00", liga=liga, prob_local=prob[0], prob_empate=prob[1], prob_visitante=prob[2])
    f.goles_local_real, f.goles_visitante_real = goles
    db.commit()


def test_sin_datos_ni_en_vivo_ni_historico_lo_dice_con_el_motivo(db):
    r = srv.por_liga(db)
    assert r["en_vivo"]["disponible"] is False and "Todavía" in r["en_vivo"]["motivo"]
    assert r["historico"]["disponible"] is False and "medir_acierto_por_liga.py" in r["historico"]["motivo"]
    c = srv.calibracion(db)
    assert c["en_vivo"]["disponible"] is False and c["historico"]["disponible"] is False


def test_en_vivo_agrupa_por_liga_con_n_acierto_e_intervalo_de_wilson(db):
    for i in range(8):
        _caso(db, f"a{i}", "Chile", (0.6, 0.2, 0.2), (2, 0) if i < 6 else (0, 1))            # 6 de 8 aciertos
    for i in range(3):
        _caso(db, f"b{i}", "Peru", (0.2, 0.2, 0.6), (0, 2))
    r = srv.por_liga(db)["en_vivo"]
    assert r["disponible"] and r["n"] == 11 and r["origen"] == "en vivo"
    chile = next(x for x in r["ligas"] if x["liga"] == "Chile")
    assert chile["n"] == 8 and chile["acierto"] == pytest.approx(0.75)
    z = 1.96                                                                                    # Wilson calculado aparte para 6/8
    centro = (0.75 + z * z / 16) / (1 + z * z / 8)
    medio = z * math.sqrt(0.75 * 0.25 / 8 + z * z / (4 * 64)) / (1 + z * z / 8)
    assert chile["ic95_acierto"] == pytest.approx([centro - medio, centro + medio], abs=1e-3)
    assert chile["confiable"] is False                                                          # menos de 30 casos
    assert [x["liga"] for x in r["ligas"]] == ["Chile", "Peru"]                                 # de mas a menos casos


def test_nunca_devuelve_partidos_sueltos(db):
    _caso(db, "secreto-123", "Chile", (0.5, 0.3, 0.2), (1, 0))
    texto = json.dumps(srv.por_liga(db)) + json.dumps(srv.calibracion(db))
    assert "secreto-123" not in texto and "partido_id" not in texto and "local" not in texto.replace("log_loss", "")


def test_la_calibracion_en_vivo_necesita_30_casos_y_muestra_tramos_con_intervalo(db):
    for i in range(12):
        _caso(db, f"k{i}", "Chile", (0.6, 0.2, 0.2), (1, 0))
    assert srv.calibracion(db)["en_vivo"]["disponible"] is False
    for i in range(30):
        _caso(db, f"m{i}", "Chile", (0.6, 0.2, 0.2), (1, 0) if i % 2 == 0 else (0, 1))
    r = srv.calibracion(db)["en_vivo"]
    assert r["disponible"] and r["n"] == 42
    tramo = next(t for t in r["tramos"] if t["tramo"] == "60-70 %")
    assert tramo["n"] == 42 and tramo["predicho"] == pytest.approx(0.6) and tramo["real"] == pytest.approx((12 + 15) / 42, abs=1e-4)
    assert tramo["ic95_real"][0] < tramo["real"] < tramo["ic95_real"][1]


def test_el_historico_se_lee_del_archivo_y_se_rotula_aparte_del_en_vivo(db, tmp_path, monkeypatch):
    archivo = tmp_path / "hist.json"
    archivo.write_text(json.dumps({"origen": ORIGEN_HIST, "n_prueba": 100, "global": {"n": 100, "acierto": 0.5}, "calibracion": [{"tramo": "50-60 %", "n": 100, "predicho": 0.55, "real": 0.5, "ic95_real": [0.4, 0.6]}],
                                   "por_liga": {"E0": {"n": 80, "acierto": 0.5, "ic95_acierto": [0.4, 0.6], "log_loss": 1.0, "ic95_log_loss": [0.9, 1.1]}, "SP1": {"n": 20, "acierto": 0.4, "ic95_acierto": [0.2, 0.6], "log_loss": 1.1, "ic95_log_loss": None}}}), encoding="utf-8")
    monkeypatch.setattr(srv, "RUTA_HISTORICO", archivo)
    r = srv.por_liga(db)
    assert r["historico"]["origen"] == ORIGEN_HIST and r["en_vivo"]["origen"] == "en vivo"
    e0, sp1 = r["historico"]["ligas"]
    assert (e0["liga"], e0["confiable"], sp1["liga"], sp1["confiable"]) == ("E0", True, "SP1", False)
    assert srv.calibracion(db)["historico"]["tramos"][0]["tramo"] == "50-60 %"


def test_un_archivo_historico_roto_se_trata_como_sin_datos(db, tmp_path, monkeypatch):
    roto = tmp_path / "roto.json"
    roto.write_text("{no es json", encoding="utf-8")
    monkeypatch.setattr(srv, "RUTA_HISTORICO", roto)
    assert srv.por_liga(db)["historico"]["disponible"] is False


def test_los_endpoints_son_publicos_y_responden_sin_sesion(db, monkeypatch):
    import httpx
    from fastapi.testclient import TestClient

    from backend.api.core.rate_limit import limiter
    from backend.api.db.session import get_db
    from backend.api.main import app

    monkeypatch.setattr(limiter, "enabled", False)

    def _db():
        yield db

    app.dependency_overrides[get_db] = _db
    app.state.http_client = httpx.AsyncClient()
    try:
        cliente = TestClient(app, raise_server_exceptions=False)
        for ruta in ("/api/v1/track-record/por-liga", "/api/v1/track-record/calibracion"):
            r = cliente.get(ruta)
            assert r.status_code == 200 and set(r.json()) == {"en_vivo", "historico", "lectura"}, (ruta, r.text[:200])
    finally:
        app.dependency_overrides.clear()


def _caso_en(db, pid, fecha, prob, goles):
    f = lab.registrar_pronostico(db, experimento_codigo="laplace_modelo", partido_id=pid, fecha_partido=fecha, local="A", visitante="B", fuente="t", variante=inf.VARIANTE_PRINCIPAL,
                                 corte_datos_en=f"{fecha}T00:00:00", hora_kickoff=f"{fecha}T21:00:00", liga="Chile", prob_local=prob[0], prob_empate=prob[1], prob_visitante=prob[2])
    f.goles_local_real, f.goles_visitante_real = goles
    db.commit()


def test_por_dia_cuenta_aciertos_y_total_de_cada_fecha_sin_partidos_sueltos(db):
    for i in range(3):
        _caso_en(db, f"d1-{i}", "2026-11-10", (0.6, 0.2, 0.2), (2, 0) if i < 2 else (0, 1))   # 2 de 3
    _caso_en(db, "d2-0", "2026-11-12", (0.2, 0.2, 0.6), (0, 3))                              # 1 de 1
    r = srv.por_dia(db, dias=30, hoy="2026-11-15")
    assert r["disponible"] is True and r["origen"] == "en vivo"
    assert r["dias"] == [{"fecha": "2026-11-10", "n": 3, "aciertos": 2}, {"fecha": "2026-11-12", "n": 1, "aciertos": 1}]
    assert "partido" not in json.dumps(r).lower().replace("partidos", "")   # nunca ids ni equipos


def test_por_dia_respeta_la_ventana_y_ordena_por_fecha(db):
    _caso_en(db, "viejo", "2026-09-01", (0.6, 0.2, 0.2), (1, 0))
    _caso_en(db, "nuevo", "2026-11-14", (0.6, 0.2, 0.2), (1, 0))
    r = srv.por_dia(db, dias=30, hoy="2026-11-15")
    assert [d["fecha"] for d in r["dias"]] == ["2026-11-14"]


def test_por_dia_sin_datos_lo_dice_con_el_motivo(db):
    r = srv.por_dia(db, dias=30, hoy="2026-11-15")
    assert r["disponible"] is False and r["dias"] == [] and "Todavía" in r["motivo"]


def test_por_dia_acota_los_dias_pedidos(db):
    assert srv.por_dia(db, dias=0, hoy="2026-11-15")["ventana_dias"] == 1
    assert srv.por_dia(db, dias=9999, hoy="2026-11-15")["ventana_dias"] == 120


def test_muestra_de_liga_suma_la_medicion_historica_por_codigo_y_lo_verificado_en_vivo():
    hist = {"CHL1": {"n": 364}, "ARG": {"n": 1872}}
    en_vivo = {"Primera División: Clausura": 2, "Otra": 5}
    r = srv.muestra_de_liga("Primera División: Clausura", "Chile", hist=hist, en_vivo=en_vivo, codigo=lambda n, p: "CHL1")
    assert r == {"n": 366, "historico": 364, "en_vivo": 2}


def test_muestra_de_liga_sin_codigo_usa_solo_lo_verificado_en_vivo_y_sin_nada_es_none():
    assert srv.muestra_de_liga("Liga rara", "Narnia", hist={"CHL1": {"n": 364}}, en_vivo={"Liga rara": 3}, codigo=lambda n, p: None) == {"n": 3, "historico": 0, "en_vivo": 3}
    assert srv.muestra_de_liga("Liga rara", "Narnia", hist={}, en_vivo={}, codigo=lambda n, p: None) is None
    assert srv.muestra_de_liga("X", "Y", hist=None, en_vivo={}, codigo=lambda n, p: "CHL1") is None   # código sin medición histórica y sin en vivo


def test_conteos_en_vivo_agrupa_por_nombre_de_liga_y_ignora_lo_sin_resultado(db):
    _caso(db, "q1", "Chile", (0.6, 0.2, 0.2), (1, 0))
    _caso(db, "q2", "Chile", (0.6, 0.2, 0.2), (0, 1))
    _caso(db, "q3", "Peru", (0.6, 0.2, 0.2), (2, 2))
    assert srv.conteos_en_vivo(db) == {"Chile": 2, "Peru": 1}

