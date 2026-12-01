"""La versión del producto vive en un solo lugar (`app.version` de `main.py`) y la reportan `/health` y el OpenAPI (plan 15, `CP-4`)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api import main

VERSION = "0.4.0"


def test_la_version_es_0_4_0_y_la_reportan_el_openapi_y_el_health():
    assert main.app.version == VERSION
    assert main.app.openapi()["info"]["version"] == VERSION
    r = TestClient(main.app).get("/health")
    assert r.status_code == 200 and r.json()["version"] == VERSION
