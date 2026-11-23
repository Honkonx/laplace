"""PEND-7: exportar a CSV los pronósticos propios ya verificados (`GET /api/v1/track-record/pronosticos.csv`), sobre una base de las MIGRACIONES REALES y el servidor real (JWT incluido).
Solo con sesión (lo público es agregado y «nunca devuelve partidos sueltos»), solo partidos terminados, sin cuotas, con tope de filas y a salvo de fórmulas de hoja de cálculo."""
from __future__ import annotations

import csv
import io
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from backend.api.core.auth_deps import ALGORITMO_JWT
from backend.api.core.config import settings
from backend.api.db.session import get_db
from backend.api.models.predicciones import PronosticoExperimental
from backend.api.services import informe_semanal as inf
from backend.api.services import laboratorio_pronosticos as lab
from backend.api.services import transparencia

RUTA = "/api/v1/track-record/pronosticos.csv"
CABECERA = ["fecha_partido", "liga", "local", "visitante", "prob_local", "prob_empate", "prob_visitante", "pick", "goles_local", "goles_visitante", "resultado", "acierto"]


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    lab.asegurar_experimentos_base(s)
    s.commit()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture()
def cliente(db):
    from backend.api.main import app

    app.dependency_overrides[get_db] = lambda: (yield db)
    yield TestClient(app)
    app.dependency_overrides.clear()


def _sesion() -> dict:
    t = jwt.encode({"sub": "u-1", "username": "u-1", "plan": "free", "rol": "usuario", "exp": datetime.now(UTC) + timedelta(hours=1)}, settings.WEB_JWT_SECRET, algorithm=ALGORITMO_JWT)
    return {"Authorization": f"Bearer {t}"}


def _caso(db, pid, fecha, goles, prob=(0.6, 0.25, 0.15), local="Colo-Colo", visitante="U de Chile", variante=None, cuotas=True):
    f = lab.registrar_pronostico(db, experimento_codigo="laplace_modelo", partido_id=pid, fecha_partido=fecha, local=local, visitante=visitante, fuente="t",
                                 variante=variante or inf.VARIANTE_PRINCIPAL, corte_datos_en=f"{fecha}T00:00:00", hora_kickoff=f"{fecha}T21:00:00", liga="Primera Chile",
                                 prob_local=prob[0], prob_empate=prob[1], prob_visitante=prob[2])
    if cuotas:
        f.cuota_local, f.cuota_empate, f.cuota_visitante = 1.8, 3.5, 4.2
    if goles is not None:
        f.goles_local_real, f.goles_visitante_real = goles
    db.commit()
    return f


def _filas(respuesta) -> list[dict]:
    return list(csv.DictReader(io.StringIO(respuesta.content.decode("utf-8-sig"))))


def test_sin_sesion_no_se_entra(cliente):
    assert cliente.get(RUTA).status_code in (401, 422)


def test_con_sesion_baja_un_csv_con_los_partidos_terminados_y_nada_mas(cliente, db):
    _caso(db, "a", "2026-11-10", (2, 0))                                 # acierta: pick Local
    _caso(db, "b", "2026-11-11", (0, 1))                                 # falla: pick Local, gana Visitante
    _caso(db, "c", "2026-11-12", None)                                   # sin resultado: no sale
    _caso(db, "d", "2026-11-13", (1, 1), variante="otra_variante")       # no es el modelo principal: no sale
    r = cliente.get(RUTA, headers=_sesion())
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"] and r.headers["content-disposition"].endswith('.csv"')
    assert r.content.decode("utf-8-sig").splitlines()[0].split(",") == CABECERA
    filas = _filas(r)
    assert [f["fecha_partido"] for f in filas] == ["2026-11-11", "2026-11-10"]            # lo más reciente primero
    assert filas[1]["pick"] == "Local" and filas[1]["resultado"] == "Local" and filas[1]["acierto"] == "1" and filas[1]["goles_local"] == "2"
    assert filas[0]["resultado"] == "Visitante" and filas[0]["acierto"] == "0"
    assert filas[0]["prob_local"] == "0.6" and filas[0]["liga"] == "Primera Chile"


def test_no_lleva_cuotas_ni_lenguaje_de_apuestas(cliente, db):
    _caso(db, "a", "2026-11-10", (2, 0))
    texto = cliente.get(RUTA, headers=_sesion()).content.decode("utf-8-sig").lower()
    assert "cuota" not in texto and "apuesta" not in texto and "1.8" not in texto and "4.2" not in texto


def test_tope_de_filas_y_sin_datos(cliente, db, monkeypatch):
    assert _filas(cliente.get(RUTA, headers=_sesion())) == []                        # vacío: solo la cabecera
    monkeypatch.setattr(transparencia, "LIMITE_CSV", 3)
    for i in range(5):
        _caso(db, f"p{i}", f"2026-11-0{i + 1}", (1, 0))
    assert [f["fecha_partido"] for f in _filas(cliente.get(RUTA, headers=_sesion()))] == ["2026-11-05", "2026-11-04", "2026-11-03"]


def test_un_nombre_que_empieza_como_formula_no_se_ejecuta_en_la_hoja(cliente, db):
    _caso(db, "a", "2026-11-10", (1, 0), local="=HYPERLINK(\"http://x\",\"a\")", visitante="+cmd|' /C calc'!A0")
    filas = _filas(cliente.get(RUTA, headers=_sesion()))
    assert filas[0]["local"].startswith("'=") and filas[0]["visitante"].startswith("'+")


def test_no_escribe_nada_en_la_base(cliente, db):
    _caso(db, "a", "2026-11-10", (2, 0))
    antes = db.query(PronosticoExperimental).count()
    cliente.get(RUTA, headers=_sesion())
    db.expire_all()
    assert db.query(PronosticoExperimental).count() == antes


def test_la_fecha_guardada_como_aaaammdd_sale_como_aaaa_mm_dd(cliente, db):
    _caso(db, "a", "20261119", (2, 1))
    _caso(db, "b", "2026-11-10", (0, 0))
    fechas = sorted(f["fecha_partido"] for f in _filas(cliente.get(RUTA, headers=_sesion())))
    assert fechas == ["2026-11-10", "2026-11-19"]

