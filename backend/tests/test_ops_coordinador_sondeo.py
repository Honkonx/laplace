"""El coordinador no da el backend por caído por un solo sondeo fallido (día de prueba 2026-11-23: 3 de 5 avisos de «backend no responde» fueron de un único sondeo)."""
from __future__ import annotations

import asyncio

import httpx

from backend.api.services import ops_coordinador


def _pedir_con(respuestas: list, monkeypatch) -> tuple[dict | None, int]:
    """Ejecuta `pedir` contra un transporte simulado que devuelve, en orden, respuestas o excepciones."""
    llamadas = {"n": 0}

    def manejador(_peticion: httpx.Request) -> httpx.Response:
        i = llamadas["n"]
        llamadas["n"] += 1
        accion = respuestas[min(i, len(respuestas) - 1)]
        if isinstance(accion, Exception):
            raise accion
        return accion

    async def sin_pausa(_segundos: float) -> None:
        return None

    monkeypatch.setattr(ops_coordinador, "_cabecera_admin", lambda: None)
    monkeypatch.setattr(ops_coordinador.asyncio, "sleep", sin_pausa)

    async def correr() -> dict | None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(manejador)) as cliente:
            pedir, _ejecutar, _enviar = ops_coordinador.crear_entradas_reales(cliente)
            return await pedir()

    return asyncio.run(correr()), llamadas["n"]


def test_un_sondeo_fallido_seguido_de_uno_bueno_no_es_un_backend_caido(monkeypatch):
    senales, llamadas = _pedir_con([httpx.ReadTimeout("lento"), httpx.Response(200, json={"latido": {"edad_s": 3}})], monkeypatch)
    assert senales == {"latido": {"edad_s": 3}} and llamadas == 2


def test_dos_sondeos_fallidos_seguidos_si_son_un_backend_caido(monkeypatch):
    senales, llamadas = _pedir_con([httpx.ConnectError("rechazado")], monkeypatch)
    assert senales is None and llamadas == 2


def test_una_respuesta_con_acceso_denegado_no_se_reintenta(monkeypatch):
    senales, llamadas = _pedir_con([httpx.Response(401)], monkeypatch)
    assert senales == {"_acceso": 401} and llamadas == 1
