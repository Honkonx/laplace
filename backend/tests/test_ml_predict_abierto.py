"""PEND-8 (DT-011): `POST /api/v1/ml/predict` se queda ABIERTO por decisión (2026-11-19): es un cálculo local del modelo, no gasta cuota, no guarda nada y lo usa el agente.
Estas pruebas fijan esa decisión sobre una base de las MIGRACIONES REALES: responde sin sesión, no escribe NADA en ninguna tabla, ignora el `partido_id` que llegue por HTTP
y su límite de peticiones sigue declarado. Si algún día se decide exigir sesión o plan, estas pruebas son las que hay que cambiar a propósito.

Qué cubre cada una (medido por mutación, 2026-11-19): exigir sesión hace fallar `test_responde_sin_sesion`. Esta base NO trae un modelo cargado, así que «no escribe nada» aquí vigila cualquier
otra escritura (tablas de apoyo, contadores); la que importa, el canal público registrando un pronóstico, la detecta con un modelo activo
`test_ml_laplace.py::test_el_endpoint_publico_ignora_el_partido_id_enviado` (falla si el router pasa a `canal="interno"`)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.api.db.session import get_db

RAIZ = Path(__file__).resolve().parents[2]
RUTA = "/api/v1/ml/predict"
ENTRADA = {"local": "Colo-Colo", "visitante": "Universidad de Chile", "liga": "Primera Chile"}


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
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


def _filas_por_tabla(db) -> dict[str, int]:
    db.expire_all()
    tablas = [r[0] for r in db.execute(text("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")).all()]
    return {t: db.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar_one() for t in tablas}


def test_responde_sin_sesion(cliente):
    r = cliente.post(RUTA, json=ENTRADA)
    assert r.status_code == 200 and "contrato" in r.json()


def test_no_escribe_nada_en_ninguna_tabla_ni_con_un_partido_id(cliente, db):
    antes = _filas_por_tabla(db)
    assert cliente.post(RUTA, json=ENTRADA).status_code == 200
    assert cliente.post(RUTA, json={**ENTRADA, "partido_id": "fixture-ajeno-123"}).status_code == 200
    assert _filas_por_tabla(db) == antes


def test_el_limite_de_peticiones_sigue_declarado():
    fijada = {(f["servicio"], f["metodo"], f["ruta"]): f for f in json.loads((RAIZ / "backend" / "tests" / "superficie_publica.json").read_text(encoding="utf-8"))["rutas"]}
    fila = fijada[("backend", "POST", RUTA)]
    assert fila["tipo"] == "publica" and fila["limite"] == "120 per 1 minute"
