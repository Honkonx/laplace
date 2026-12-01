"""DT-8: `/health` calcula la cola y el esquema como mucho una vez cada PLAZO_HEALTH_S, devuelve lo mismo y ve un cambio pasado el plazo."""
from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from backend.api import main
from backend.api.core import esquema as esquema_mod
from backend.api.core.rate_limit import limiter


@pytest.fixture()
def cliente(monkeypatch):
    monkeypatch.setattr(limiter, "enabled", False)
    return TestClient(main.app, raise_server_exceptions=False)


def _contadores(monkeypatch):
    llamadas = {"cola": 0, "esquema": 0}

    def cola():
        llamadas["cola"] += 1
        return {"disponible": True, "pendientes": llamadas["cola"]}

    def esquema():
        llamadas["esquema"] += 1
        return {"al_dia": True, "lecturas": llamadas["esquema"]}

    monkeypatch.setattr(main, "_estado_verificacion", cola)
    monkeypatch.setattr(esquema_mod, "estado_esquema", esquema)
    return llamadas


def test_cincuenta_llamadas_seguidas_leen_la_cola_y_el_esquema_una_sola_vez(cliente, monkeypatch):
    llamadas = _contadores(monkeypatch)
    cuerpos = [cliente.get("/health").json() for _ in range(50)]
    assert llamadas == {"cola": 1, "esquema": 1}
    assert all(c == cuerpos[0] for c in cuerpos)                     # y el contenido es el mismo en todas
    assert set(cuerpos[0]) == {"status", "component", "version", "commit", "verificacion", "consenso", "esquema"}   # las de antes y `commit` (AUT-28)


def test_pasado_el_plazo_se_vuelve_a_leer_y_el_cambio_se_ve(monkeypatch):
    llamadas = _contadores(monkeypatch)
    main.limpiar_cache_health()
    a = main._partes_caras_de_health(reloj=lambda: 100.0)
    b = main._partes_caras_de_health(reloj=lambda: 100.0 + main.PLAZO_HEALTH_S - 0.1)
    assert a == b and llamadas == {"cola": 1, "esquema": 1}
    c = main._partes_caras_de_health(reloj=lambda: 100.0 + main.PLAZO_HEALTH_S)
    assert c != a and llamadas == {"cola": 2, "esquema": 2}


def test_no_deja_una_linea_de_alembic_por_llamada(cliente, caplog):
    main.limpiar_cache_health()
    with caplog.at_level(logging.INFO):
        cliente.get("/health")
        una = sum(1 for r in caplog.records if r.name.startswith("alembic"))
        caplog.clear()
        for _ in range(49):
            cliente.get("/health")
        resto = sum(1 for r in caplog.records if r.name.startswith("alembic"))
    assert resto == 0, (una, resto)                                   # las 49 siguientes no vuelven a leer las migraciones
