"""Control del modo automático por Telegram (AUT-26): `/automatico` con botones Activar y Pausar (la pausa pide confirmación) y `/informe`, solo para administradores y con el mismo resultado que la web.
El backend se simula en el límite (la función que lo llama); los botones y los manejadores son los reales."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from backend.api.bot import laplace_agent_bot as bot
from backend.api.bot import laplace_agent_bot_ops as ops
from backend.api.core.config import settings

ADMIN, OTRO = 1, 42
ACTIVO = {"activo": True, "cambiado_en": None, "cambiado_por": None, "motivo": None, "guardado": {"pronosticos_24h": 12, "verificados_24h": 5, "en_cola": 3},
          "ciclo": {"en": "2026-11-25T15:00:00", "estado": "ok", "problemas": []}}
PAUSA = {**ACTIVO, "activo": False, "cambiado_en": "2026-11-25T15:10:00", "cambiado_por": "telegram:1"}


@pytest.fixture(autouse=True)
def _admin(monkeypatch):
    monkeypatch.setattr(type(settings), "admin_ids", property(lambda self: [str(ADMIN)]))
    for nombre in ("AGENT_TELEGRAM_ALLOWED_IDS", "AGENT_TELEGRAM_BLOCKED_IDS", "AGENT_TELEGRAM_RATE_PER_MIN"):
        monkeypatch.delenv(nombre, raising=False)
    from backend.api.services import agent_guard

    agent_guard.resetear_contadores()
    agent_guard._VENTANA_CHAT.clear()


def _mensaje(user_id=ADMIN, texto="/automatico"):
    enviados: list[tuple] = []

    async def reply_text(t, reply_markup=None, **kw):
        enviados.append((t, reply_markup))

    return SimpleNamespace(effective_user=SimpleNamespace(id=user_id), effective_chat=SimpleNamespace(id=user_id), effective_message=SimpleNamespace(text=texto, reply_text=reply_text), enviados=enviados)


def _boton(dato, user_id=ADMIN):
    log: dict = {"respuestas": [], "ediciones": []}

    async def answer(texto=None, show_alert=False):
        log["respuestas"].append((texto, show_alert))

    async def edit_message_text(t, reply_markup=None, **kw):
        log["ediciones"].append((t, reply_markup))

    async def edit_message_reply_markup(reply_markup=None):
        log["ediciones"].append(("(sin botones)", reply_markup))

    consulta = SimpleNamespace(data=dato, answer=answer, edit_message_text=edit_message_text, edit_message_reply_markup=edit_message_reply_markup)
    return SimpleNamespace(callback_query=consulta, effective_user=SimpleNamespace(id=user_id), effective_chat=SimpleNamespace(id=user_id)), log


def _botones(markup):
    return [(b.text, b.callback_data) for fila in markup.inline_keyboard for b in fila]


def _backend(monkeypatch, respuestas: dict):
    llamadas: list[tuple] = []

    async def falso(update, metodo, ruta, cuerpo=None):
        llamadas.append((metodo, ruta, cuerpo))
        r = respuestas[(metodo, ruta)]
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(ops, "_backend", falso)
    return llamadas


def test_automatico_activo_muestra_el_estado_y_el_boton_de_pausar(monkeypatch):
    _backend(monkeypatch, {("GET", "/api/v1/ops/automatico"): ACTIVO})
    u = _mensaje()
    asyncio.run(ops.cmd_automatico(u, SimpleNamespace(args=[])))
    texto, markup = u.enviados[0]
    assert "ACTIVO" in texto and "12 pronósticos" in texto and _botones(markup) == [("Pausar", "auto:pedir:pausa")]


def test_automatico_en_pausa_ofrece_activar(monkeypatch):
    _backend(monkeypatch, {("GET", "/api/v1/ops/automatico"): PAUSA})
    u = _mensaje()
    asyncio.run(ops.cmd_automatico(u, SimpleNamespace(args=[])))
    texto, markup = u.enviados[0]
    assert "EN PAUSA" in texto and _botones(markup) == [("Activar", "auto:aplicar:activar")]


def test_quien_no_es_administrador_no_ve_ni_cambia_nada(monkeypatch):
    llamadas = _backend(monkeypatch, {("GET", "/api/v1/ops/automatico"): ACTIVO})
    u = _mensaje(user_id=OTRO)
    asyncio.run(ops.cmd_automatico(u, SimpleNamespace(args=[])))
    assert llamadas == [] and "administrador" in u.enviados[0][0].lower()
    b, log = _boton("auto:aplicar:pausa", user_id=OTRO)
    asyncio.run(ops.decidir_automatico(b, SimpleNamespace()))
    assert llamadas == [] and log["respuestas"][0][1] is True


def test_pausar_pide_confirmacion_y_solo_entonces_llama_al_backend(monkeypatch):
    llamadas = _backend(monkeypatch, {("POST", "/api/v1/ops/automatico"): {**PAUSA, "puesta_al_dia": []}})
    b, log = _boton("auto:pedir:pausa")
    asyncio.run(ops.decidir_automatico(b, SimpleNamespace()))
    texto, markup = log["ediciones"][0]
    assert "¿Pausar?" in texto and ("Sí, pausar", "auto:aplicar:pausa") in _botones(markup) and llamadas == []
    b2, log2 = _boton("auto:aplicar:pausa")
    asyncio.run(ops.decidir_automatico(b2, SimpleNamespace()))
    assert llamadas == [("POST", "/api/v1/ops/automatico", {"activo": False, "motivo": "desde Telegram"})]
    assert "EN PAUSA" in log2["ediciones"][0][0] and _botones(log2["ediciones"][0][1]) == [("Activar", "auto:aplicar:activar")]


def test_activar_llama_al_backend_y_cuenta_la_puesta_al_dia(monkeypatch):
    llamadas = _backend(monkeypatch, {("POST", "/api/v1/ops/automatico"): {**ACTIVO, "puesta_al_dia": ["reanudar_recuperacion", "reanudar_ciclo"]}})
    b, log = _boton("auto:aplicar:activar")
    asyncio.run(ops.decidir_automatico(b, SimpleNamespace()))
    assert llamadas == [("POST", "/api/v1/ops/automatico", {"activo": True, "motivo": "desde Telegram"})]
    assert "ACTIVO" in log["ediciones"][0][0] and "puesta al día" in log["ediciones"][0][0].lower()


def test_cancelar_no_cambia_nada(monkeypatch):
    llamadas = _backend(monkeypatch, {})
    b, log = _boton("auto:cancelar:x")
    asyncio.run(ops.decidir_automatico(b, SimpleNamespace()))
    assert llamadas == [] and log["respuestas"][0][0] == "Sin cambios"


def test_si_el_backend_no_responde_lo_dice_y_no_rompe(monkeypatch):
    _backend(monkeypatch, {("GET", "/api/v1/ops/automatico"): RuntimeError("caído"), ("POST", "/api/v1/ops/automatico"): RuntimeError("caído")})
    u = _mensaje()
    asyncio.run(ops.cmd_automatico(u, SimpleNamespace(args=[])))
    assert "No pude leer" in u.enviados[0][0]
    b, log = _boton("auto:aplicar:pausa")
    asyncio.run(ops.decidir_automatico(b, SimpleNamespace()))
    assert log["respuestas"][0][1] is True and log["ediciones"] == []


def test_informe_manda_el_texto_del_backend_y_valida_la_fecha(monkeypatch):
    llamadas = _backend(monkeypatch, {("GET", "/api/v1/ops/informe-diario"): {"informe": {}, "texto": "Informe del 2026-11-25: 4 partidos cerrados de 5."},
                                      ("GET", "/api/v1/ops/informe-diario?fecha=2026-11-24"): {"informe": {}, "texto": "Informe del 2026-11-24: x"}})
    u = _mensaje(texto="/informe")
    asyncio.run(ops.cmd_informe(u, SimpleNamespace(args=[])))
    assert u.enviados[0][0].startswith("Informe del 2026-11-25")
    u2 = _mensaje(texto="/informe 2026-11-24")
    asyncio.run(ops.cmd_informe(u2, SimpleNamespace(args=["2026-11-24"])))
    assert u2.enviados[0][0].startswith("Informe del 2026-11-24")
    u3 = _mensaje(texto="/informe ayer")
    asyncio.run(ops.cmd_informe(u3, SimpleNamespace(args=["ayer"])))
    assert "AAAA-MM-DD" in u3.enviados[0][0] and len(llamadas) == 2


def test_los_comandos_y_el_boton_estan_registrados_en_el_bot_del_agente():
    from backend.api.bot import laplace_agent_bot_formato as f

    assert "automatico" in {n for n, _ in f.COMANDOS_ADMIN} and "informe" in {n for n, _ in f.COMANDOS_ADMIN}
    assert bot.cmd_automatico is ops.cmd_automatico and bot.decidir_automatico is ops.decidir_automatico
