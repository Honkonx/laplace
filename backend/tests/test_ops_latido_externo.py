"""OP-12: el latido hacia fuera avisa a un monitor externo que el coordinador vive, sin romper nada cuando falla."""
from __future__ import annotations

import asyncio
import logging

import httpx

from backend.api.services import ops_coordinador as oc

URL_SECRETA = "https://monitor.ejemplo.test/ping/abc123-secreto"


def _cliente(manejador) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(manejador))


def _correr(corrutina):
    return asyncio.run(corrutina)


def test_con_url_hace_un_get_y_devuelve_true():
    vistas = []

    def manejador(req: httpx.Request) -> httpx.Response:
        vistas.append((req.method, str(req.url)))
        return httpx.Response(200)

    async def caso():
        async with _cliente(manejador) as c:
            return await oc.latido_externo(c, URL_SECRETA)

    assert _correr(caso()) is True
    assert vistas == [("GET", URL_SECRETA)]


def test_sin_url_no_hace_ninguna_peticion(monkeypatch):
    monkeypatch.setattr(oc.settings, "OPS_LATIDO_EXTERNO_URL", "")
    llamadas = []

    async def caso():
        async with _cliente(lambda req: llamadas.append(req) or httpx.Response(200)) as c:
            return await oc.latido_externo(c)

    assert _correr(caso()) is False
    assert llamadas == []


def test_la_url_de_la_configuracion_se_usa_cuando_no_se_pasa(monkeypatch):
    monkeypatch.setattr(oc.settings, "OPS_LATIDO_EXTERNO_URL", URL_SECRETA)
    vistas = []

    async def caso():
        async with _cliente(lambda req: vistas.append(str(req.url)) or httpx.Response(200)) as c:
            return await oc.latido_externo(c)

    assert _correr(caso()) is True
    assert vistas == [URL_SECRETA]


def test_un_error_http_o_sin_red_devuelve_false_sin_lanzar_y_sin_registrar_la_url(caplog):
    def sin_red(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sin red")

    async def caso(manejador):
        async with _cliente(manejador) as c:
            return await oc.latido_externo(c, URL_SECRETA)

    with caplog.at_level(logging.WARNING):
        assert _correr(caso(lambda req: httpx.Response(500))) is False
        assert _correr(caso(sin_red)) is False
    texto = " ".join(r.getMessage() for r in caplog.records)
    assert "abc123" not in texto and "monitor.ejemplo" not in texto
    assert "HTTP 500" in texto and "ConnectError" in texto
