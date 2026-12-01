"""Servidor estático de la PWA (`backend.api.pwa_estatica`, puerto 9004): rutas de la SPA, caché, 404 y que no se pueda salir de `pwa/dist`.
El HTML, el service worker y el manifest nunca se cachean de forma persistente; solo los recursos con hash (`deploy-safety.md`)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api import pwa_estatica as pwa


@pytest.fixture()
def dist(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>PWA</html>", encoding="utf-8")
    (tmp_path / "sw.js").write_text("// sw", encoding="utf-8")
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "icono.png").write_bytes(b"png")
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path.parent / "secreto.txt").write_text("NO-SALIR", encoding="utf-8")
    monkeypatch.setattr(pwa, "_BASE", tmp_path.resolve())
    return TestClient(pwa.app)


def test_la_raiz_y_las_rutas_profundas_devuelven_la_aplicacion_sin_cache(dist):
    for ruta in ("/", "/ligas/serie-a", "/partido/123"):
        r = dist.get(ruta)
        assert r.status_code == 200 and "PWA" in r.text and r.headers["cache-control"] == "no-cache", ruta


def test_el_service_worker_y_el_manifest_no_se_cachean(dist):
    for ruta in ("/sw.js", "/manifest.json"):
        assert dist.get(ruta).headers["cache-control"] == "no-cache", ruta


def test_los_recursos_con_hash_llevan_cache_larga_e_inmutable(dist):
    assert dist.get("/assets/index-abc123.js").headers["cache-control"] == "public, max-age=31536000, immutable"


def test_otros_archivos_llevan_cache_corta(dist):
    assert dist.get("/icono.png").headers["cache-control"] == "public, max-age=3600"


def test_un_archivo_inexistente_con_extension_es_404_y_no_la_aplicacion(dist):
    assert dist.get("/falta.js").status_code == 404


@pytest.mark.parametrize("ruta", ["/../secreto.txt", "/%2e%2e/secreto.txt", "/..%2fsecreto.txt", "/assets/../../secreto.txt", "/assets/%2e%2e/%2e%2e/secreto.txt"])
def test_no_se_puede_salir_de_la_carpeta_compilada(dist, ruta):
    r = dist.get(ruta)
    assert "NO-SALIR" not in r.text and r.status_code in (200, 404)   # 200 solo si cae en la aplicación; nunca el contenido de fuera


def test_el_health_dice_que_es_la_pwa_estatica(dist):
    assert dist.get("/health").json() == {"status": "ok", "component": "pwa-static"}


def test_sin_compilar_el_health_y_las_rutas_dan_503(tmp_path, monkeypatch):
    monkeypatch.setattr(pwa, "_BASE", (tmp_path / "no-existe").resolve())
    cliente = TestClient(pwa.app)
    assert cliente.get("/health").status_code == 503 and cliente.get("/ligas").status_code == 503


def test_no_publica_la_documentacion_de_la_api(dist):
    assert dist.get("/openapi.json").status_code == 404
