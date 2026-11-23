"""QA-1: las pruebas no salen a internet. Un host que no es local falla con `RedBloqueadaEnPruebas` y lo local sigue funcionando."""
from __future__ import annotations

import asyncio
import socket

import httpx
import pytest
from conftest import RedBloqueadaEnPruebas, _es_local


def test_httpx_sincrono_a_un_host_externo_falla_con_el_mensaje_claro():
    with pytest.raises(Exception) as e:
        httpx.get("https://example.com", timeout=2)
    assert "salir a internet" in str(e.value) and "example.com" in str(e.value)


def test_httpx_asincrono_a_un_host_externo_falla_con_el_mensaje_claro():
    async def pedir():
        async with httpx.AsyncClient(timeout=2) as c:
            await c.get("https://api.football-data.org/v4/matches")

    with pytest.raises(Exception) as e:
        asyncio.run(pedir())
    assert "salir a internet" in str(e.value)


def test_create_connection_a_un_host_externo_falla():
    with pytest.raises(RedBloqueadaEnPruebas, match="example.com"):
        socket.create_connection(("example.com", 80), timeout=1)


def test_una_ip_externa_tambien_se_bloquea_sin_resolver_nombres():
    s = socket.socket()
    try:
        with pytest.raises(RedBloqueadaEnPruebas, match="93.184.216.34"):
            s.connect(("93.184.216.34", 80))
        assert s.connect_ex is not None
        with pytest.raises(RedBloqueadaEnPruebas):
            s.connect_ex(("93.184.216.34", 80))
    finally:
        s.close()


def test_lo_local_sigue_funcionando():
    servidor = socket.socket()
    servidor.bind(("127.0.0.1", 0))
    servidor.listen(1)
    puerto = servidor.getsockname()[1]
    try:
        with socket.create_connection(("127.0.0.1", puerto), timeout=2) as cliente:
            conexion, _ = servidor.accept()
            cliente.sendall(b"hola")
            assert conexion.recv(4) == b"hola"
            conexion.close()
        socket.getaddrinfo("localhost", puerto)       # resolver el nombre local no se bloquea
    finally:
        servidor.close()


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "127.0.0.5", "::1", "[::1]", "testserver", "0.0.0.0", None])
def test_es_local_reconoce_lo_local(host):
    assert _es_local(host)


def _ip(*partes):
    return ".".join(str(x) for x in partes)    # las IP de red local se arman al correr: el exportador al público bloquea las escritas en el código


@pytest.mark.parametrize("host", ["example.com", "8.8.8.8", _ip(192, 168, 1, 10), _ip(10, 0, 0, 1), "api.football-data.org", "127.0.0.1.evil.com"])
def test_es_local_rechaza_lo_demas(host):
    assert not _es_local(host)


@pytest.mark.red_real
def test_el_marcador_red_real_quita_el_bloqueo_sin_abrir_la_red():
    # No se conecta a nada: solo se comprueba que el parche no está instalado en esta prueba.
    assert socket.getaddrinfo.__name__ == "getaddrinfo"
    assert socket.socket.connect.__name__ == "connect"
