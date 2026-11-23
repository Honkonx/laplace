"""D-6 (prueba larga en Windows, 2026-11-20): un fallo transitorio de red en el arranque del bot de Telegram lo dejaba apagado hasta el siguiente reinicio del backend. Ahora se reintenta en segundo plano con espera creciente y el cierre lo detiene."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from backend.api import main
from backend.api.bot import laplace_bot


class _Actualizador:
    def __init__(self, falla: bool):
        self.falla, self.detenido = falla, False

    async def start_polling(self):
        if self.falla:
            raise ConnectionError("sin red")

    async def stop(self):
        self.detenido = True


class _BotFalso:
    """Un bot falso: los `fallos` primeros arranques lanzan un error de red; los siguientes funcionan."""

    creados: list["_BotFalso"] = []

    def __init__(self, falla: bool):
        self.bot_data: dict = {}
        self.updater = _Actualizador(falla)
        self.parado = self.apagado = False
        _BotFalso.creados.append(self)

    async def initialize(self): ...
    async def start(self): ...

    async def stop(self):
        self.parado = True

    async def shutdown(self):
        self.apagado = True


@pytest.fixture()
def entorno(monkeypatch):
    _BotFalso.creados = []
    llamadas = {"n": 0, "fallos": 2}

    def construir():
        llamadas["n"] += 1
        return _BotFalso(falla=llamadas["n"] <= llamadas["fallos"])

    async def registrar_menu(_app): ...

    monkeypatch.setattr(laplace_bot, "construir_app", construir)
    monkeypatch.setattr(laplace_bot, "registrar_menu", registrar_menu)
    monkeypatch.setattr(main.settings, "TELEGRAM_BOT_TOKEN", "token-de-prueba")
    monkeypatch.setattr(main, "ESPERAS_REINTENTO_BOT", (0,))
    app = SimpleNamespace(state=SimpleNamespace(http_client=object()))
    return app, llamadas


def test_un_arranque_que_falla_devuelve_none_y_suelta_lo_que_quedo_a_medias(entorno):
    app, _ = entorno
    assert asyncio.run(main._arrancar_bot_telegram(app)) is None
    assert _BotFalso.creados[0].apagado  # no queda un bot a medio iniciar


def test_el_reintento_deja_el_bot_en_marcha_tras_fallos_de_red(entorno):
    app, llamadas = entorno
    asyncio.run(asyncio.wait_for(main._reintentar_bot_telegram(app), timeout=10))
    assert llamadas["n"] == 3  # dos fallos y un tercer intento bueno
    assert app.state.bot_app is _BotFalso.creados[-1]


def test_el_cierre_detiene_el_bot_que_arranco_por_reintento(entorno):
    app, _ = entorno

    async def escenario():
        app.state.tarea_reintento_bot = asyncio.create_task(main._reintentar_bot_telegram(app))
        await app.state.tarea_reintento_bot
        planificador = SimpleNamespace(shutdown=lambda wait=False: None)
        app.state.http_client = SimpleNamespace(aclose=_nada)
        await main._detener(app, planificador, None)

    async def _nada():
        return None

    asyncio.run(escenario())
    assert app.state.bot_app.parado and app.state.bot_app.apagado and app.state.bot_app.updater.detenido


def test_el_cierre_cancela_un_reintento_que_sigue_esperando(entorno):
    app, llamadas = entorno
    llamadas["fallos"] = 10**6  # nunca arranca

    async def escenario():
        app.state.tarea_reintento_bot = asyncio.create_task(main._reintentar_bot_telegram(app))
        await asyncio.sleep(0.05)
        app.state.http_client = SimpleNamespace(aclose=_nada)
        await main._detener(app, SimpleNamespace(shutdown=lambda wait=False: None), None)
        return app.state.tarea_reintento_bot.cancelled()

    async def _nada():
        return None

    assert asyncio.run(escenario()) is True


def test_el_arranque_engancha_el_reintento_cuando_el_primer_intento_falla():
    import inspect

    fuente = inspect.getsource(main.lifespan)
    assert "_reintentar_bot_telegram" in fuente and "tarea_reintento_bot" in fuente
