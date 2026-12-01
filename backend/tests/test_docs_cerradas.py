"""`/docs`, `/redoc` y `/openapi.json` van cerrados por defecto: al publicar por un túnel describirían todas las rutas, también las de administración (análisis 2026-11-30: 114 rutas en el backend y 38 en el agente respondían 200)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api import agent_main, main
from backend.api.core.config import opciones_de_documentacion

RUTAS = ("/docs", "/redoc", "/openapi.json")


@pytest.mark.parametrize("modulo", [main, agent_main], ids=["backend", "agente"])
def test_la_documentacion_interactiva_no_responde_por_defecto(modulo):
    cliente = TestClient(modulo.app)
    assert [cliente.get(r).status_code for r in RUTAS] == [404, 404, 404]


@pytest.mark.parametrize("modulo", [main, agent_main], ids=["backend", "agente"])
def test_la_documentacion_cerrada_no_rompe_la_api(modulo):
    cliente = TestClient(modulo.app)
    assert cliente.get("/health").status_code == 200
    assert modulo.app.openapi()["paths"]            # la superficie sigue calculándose para las pruebas y los generadores


def test_con_la_variable_la_documentacion_se_habilita(monkeypatch):
    monkeypatch.setenv("LAPLACE_DOCS", "1")
    assert opciones_de_documentacion() == {}
    monkeypatch.setenv("LAPLACE_DOCS", "0")
    assert opciones_de_documentacion() == {"docs_url": None, "redoc_url": None, "openapi_url": None}
    monkeypatch.delenv("LAPLACE_DOCS")
    assert opciones_de_documentacion()["openapi_url"] is None


def test_la_ruta_abierta_del_agente_no_revela_la_url_interna(monkeypatch):
    from backend.api.core.config import settings

    monkeypatch.setattr(settings, "SPORTS_BACKEND_URL", "http://backend-interno:8000")
    cuerpo = TestClient(agent_main.app).get("/dependencies/sports").json()
    assert "backend-interno" not in str(cuerpo) and "url" not in cuerpo
