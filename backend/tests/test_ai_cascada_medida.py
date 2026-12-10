"""MI-2 (plan modelo/16): la cascada de IA se ordena por la tasa de éxito medida y un 429 aparta al proveedor lo que pide `Retry-After`. Red simulada; nunca gasta cuota."""
from __future__ import annotations

import asyncio

import httpx
import pytest

from backend.api.core.config import settings
from backend.api.services import ai_client, ai_metrics


@pytest.fixture(autouse=True)
def _limpio(monkeypatch):
    monkeypatch.setattr(ai_client, "BACKOFF_REINTENTO_SEGUNDOS", 0)
    for clave in ("GOOGLE_API_KEY", "GROQ_API_KEY", "OLLAMA_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setattr(settings, clave, "")
    for rol in ("BOT", "AGENTE", "CANAL", "LABORATORIO"):
        monkeypatch.setattr(settings, f"AI_ROUTING_{rol}", "")
    ai_client.reiniciar_enfriamientos()
    ai_metrics.resetear()
    yield
    ai_client.reiniciar_enfriamientos()
    ai_metrics.resetear()


def test_sin_medidas_el_orden_es_el_configurado(monkeypatch):
    monkeypatch.setattr(ai_metrics, "tasas_de_exito", lambda *a, **k: {})
    assert ai_client.orden_efectivo("bot") == ai_client.ROUTING_DEFAULT["bot"]


def test_el_proveedor_medido_como_mejor_pasa_adelante_y_el_peor_atras(monkeypatch):
    # medición real del 2026-12-09: Gemini 59 % frente a Groq 93 %
    monkeypatch.setattr(ai_metrics, "tasas_de_exito", lambda *a, **k: {"gemini": 0.59, "groq": 0.93})
    orden = ai_client.orden_efectivo("bot")
    assert orden[0] == "groq" and orden[-1] == "gemini"
    assert set(orden) == set(ai_client.ROUTING_DEFAULT["bot"])           # no se pierde ni se agrega ninguno


def test_un_orden_fijado_a_mano_no_se_reordena(monkeypatch):
    monkeypatch.setattr(settings, "AI_ROUTING_BOT", "gemini,groq")
    monkeypatch.setattr(ai_metrics, "tasas_de_exito", lambda *a, **k: {"gemini": 0.1, "groq": 0.99})
    assert ai_client.orden_efectivo("bot") == ("gemini", "groq")


def test_las_tasas_salen_de_la_tabla_y_ignoran_lo_que_tiene_pocos_intentos(base_migrada, monkeypatch):
    from backend.api.models.metricas import MetricaIaProveedor

    sesion = base_migrada()   # una sola base: cada llamada construye otra
    with sesion() as db:
        for i in range(12):
            db.add(MetricaIaProveedor(proveedor="groq", exitoso=1 if i < 11 else 0, latencia_ms=100.0, creado_en=ai_metrics._now_str()))
        for _ in range(3):
            db.add(MetricaIaProveedor(proveedor="ollama_cloud", exitoso=0, latencia_ms=100.0, creado_en=ai_metrics._now_str()))
        db.add(MetricaIaProveedor(proveedor="gemini", exitoso=1, latencia_ms=1.0, creado_en="2020-01-01 00:00:00"))   # fuera de la ventana de 7 días
        db.commit()
    monkeypatch.setattr(ai_metrics, "SessionLocal", sesion)
    ai_metrics.resetear()
    assert ai_metrics.tasas_de_exito() == {"groq": round(11 / 12, 4)}


def test_sin_tabla_las_tasas_son_vacias_y_no_rompen(monkeypatch):
    def _rota():
        raise RuntimeError("sin base")

    monkeypatch.setattr(ai_metrics, "SessionLocal", _rota)
    ai_metrics.resetear()
    assert ai_metrics.tasas_de_exito() == {}


def _red_con_429(monkeypatch, retry_after: str | None, llamadas: list[str]):
    async def falso(self, url, **kw):
        nombre = "groq" if url == ai_client.GROQ_URL else "gemini"
        llamadas.append(nombre)
        if nombre == "groq":
            cab = {"Retry-After": retry_after} if retry_after is not None else {}
            return httpx.Response(429, json={}, headers=cab, request=httpx.Request("POST", url))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "de gemini"}]}}]}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", falso)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "fake")
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "fake")
    monkeypatch.setattr(settings, "AI_ROUTING_BOT", "groq,gemini")
    monkeypatch.setattr(ai_metrics, "tasas_de_exito", lambda *a, **k: {})


def test_un_429_aparta_al_proveedor_y_la_cascada_sigue(monkeypatch):
    llamadas: list[str] = []
    _red_con_429(monkeypatch, "30", llamadas)
    assert asyncio.run(ai_client.generar_texto_ia_con_meta("hola"))[1] == "gemini"
    asyncio.run(ai_client.generar_texto_ia_con_meta("hola"))
    assert llamadas.count("groq") == 2                                    # solo el primer mensaje (intento y reintento); el segundo ni lo intentó
    assert 0 < ai_client.proveedores_fuera()["groq"] <= 30                # respeta Retry-After


def test_el_enfriamiento_por_429_tiene_tope_y_valor_por_defecto():
    def error(cabecera):
        r = httpx.Response(429, headers={"Retry-After": cabecera} if cabecera is not None else {}, request=httpx.Request("POST", "https://x"))
        return httpx.HTTPStatusError("429", request=r.request, response=r)

    assert ai_client._segundos_de_enfriamiento_429(error("999999")) == ai_client.SEGUNDOS_FUERA_POR_LIMITE_MAXIMO
    assert ai_client._segundos_de_enfriamiento_429(error(None)) == ai_client.SEGUNDOS_FUERA_POR_LIMITE
    assert ai_client._segundos_de_enfriamiento_429(error("abc")) == ai_client.SEGUNDOS_FUERA_POR_LIMITE


def test_la_ruta_con_herramientas_tambien_respeta_el_enfriamiento(monkeypatch):
    from backend.api.services import ai_herramientas

    intentados: list[str] = []

    async def _con(client, nombre, *a, **k):
        intentados.append(nombre)
        return {"texto": "ok", "proveedor": nombre, "modelo": "m", "herramientas_usadas": []}

    monkeypatch.setattr(ai_herramientas, "_con_proveedor", _con)
    monkeypatch.setattr(ai_metrics, "tasas_de_exito", lambda *a, **k: {})
    ai_client._FUERA_HASTA["groq"] = ai_client.time.monotonic() + 600     # sin créditos
    monkeypatch.setattr(settings, "AI_ROUTING_AGENTE", "groq,gemini")
    out = asyncio.run(ai_herramientas.consultar("hola", [], rol="agente"))
    assert intentados == ["gemini"] and out["proveedor"] == "gemini"
