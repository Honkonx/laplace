"""Registro único de topes (AUT-34): con los defectos nada cambia; un ajuste guardado manda sobre el entorno; «sin límite» es una elección explícita; un ajuste corrupto no rompe nada."""
from __future__ import annotations

import pytest

from backend.api.core import cuotas
from backend.api.core.config import settings


@pytest.fixture(autouse=True)
def _sin_ajustes(monkeypatch):
    """Sin base y sin variables de entorno de topes: solo cuentan los defectos, salvo lo que cada prueba ponga."""
    for t in cuotas.TOPES:
        if t.entorno:
            monkeypatch.delenv(t.entorno, raising=False)
    ajustes: dict = {}
    monkeypatch.setattr(cuotas, "_leer_ajustes", lambda: ajustes)
    return ajustes


DEFECTOS_DE_HOY = {
    "odds_refresco_dia": 4, "standings_refresco_dia": 12, "colector_peticiones_dia": 8, "livescore_fechas_corrida": 3, "apif_consultas_corrida": 5,
    "ia_hipotesis_dia": 12, "ia_hipotesis_ciclo": 2, "ia_partidos_top_picks": 5,
}


@pytest.mark.parametrize("clave, esperado", sorted(DEFECTOS_DE_HOY.items()))
def test_con_los_defectos_valen_los_mismos_topes_de_siempre(clave, esperado):
    assert cuotas.valor(clave) == esperado and cuotas.modo(clave) == "defecto"


def test_la_variable_de_entorno_que_ya_existia_sigue_valiendo(monkeypatch):
    monkeypatch.setenv("LAPLACE_COLECTOR_MAX_PETICIONES_DIA", "20")
    assert cuotas.valor("colector_peticiones_dia") == 20
    monkeypatch.setenv("LAPLACE_COLECTOR_MAX_PETICIONES_DIA", "no-es-un-numero")
    assert cuotas.valor("colector_peticiones_dia") == 8                 # inválida: el defecto


def test_los_campos_de_configuracion_que_ya_existian_siguen_valiendo(monkeypatch):
    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_DIA", 7)
    assert cuotas.valor("ia_hipotesis_dia") == 7


def test_un_ajuste_guardado_manda_sobre_el_entorno_y_sobre_el_defecto(monkeypatch, _sin_ajustes):
    monkeypatch.setenv("LAPLACE_REFRESCO_ODDS_MAX_DIA", "6")
    _sin_ajustes["odds_refresco_dia"] = {"modo": "limite", "valor": 30}
    assert cuotas.valor("odds_refresco_dia") == 30 and cuotas.modo("odds_refresco_dia") == "limite"


def test_sin_limite_devuelve_el_valor_enorme_y_se_reconoce(_sin_ajustes):
    _sin_ajustes["bot_partidos_dia"] = {"modo": "sin_limite"}
    assert cuotas.valor("bot_partidos_dia") >= cuotas.SIN_LIMITE and cuotas.es_sin_limite("bot_partidos_dia") and cuotas.modo("bot_partidos_dia") == "sin_limite"
    assert next(c for c in cuotas.catalogo() if c["clave"] == "bot_partidos_dia")["vigente"] is None


def test_un_tope_de_cero_es_cero_y_no_el_defecto(_sin_ajustes):
    _sin_ajustes["apif_referencia_dia"] = {"modo": "limite", "valor": 0}
    assert cuotas.valor("apif_referencia_dia") == 0


@pytest.mark.parametrize("ajuste", [{"modo": "limite", "valor": -3}, {"modo": "limite", "valor": "x"}, {"modo": "raro"}, "texto", None, {"modo": "limite"}])
def test_un_ajuste_corrupto_se_ignora_y_vale_el_defecto(_sin_ajustes, ajuste):
    _sin_ajustes["colector_peticiones_dia"] = ajuste
    assert cuotas.valor("colector_peticiones_dia") == 8 and cuotas.modo("colector_peticiones_dia") == "defecto"


def test_si_no_se_puede_leer_la_base_vale_el_defecto(monkeypatch):
    monkeypatch.undo()                                                     # quita el doble de `_leer_ajustes`
    cuotas.reiniciar_cache()
    monkeypatch.setattr("backend.api.db.session.SessionLocal", lambda: (_ for _ in ()).throw(RuntimeError("sin base")))
    assert cuotas.valor("colector_peticiones_dia") == 8
    cuotas.reiniciar_cache()


def test_una_clave_inexistente_se_nota():
    with pytest.raises(KeyError):
        cuotas.valor("no_existe")


def test_validar_acepta_lo_correcto_y_rechaza_el_resto():
    assert cuotas.validar("bot_partidos_dia", "limite", "30") == {"modo": "limite", "valor": 30}
    assert cuotas.validar("bot_partidos_dia", "sin_limite") == {"modo": "sin_limite"}
    for malo in (("bot_partidos_dia", "limite", "-1"), ("bot_partidos_dia", "limite", "abc"), ("bot_partidos_dia", "otro", 3), ("bot_partidos_dia", "limite", 10 ** 9)):
        with pytest.raises(ValueError):
            cuotas.validar(*malo)


def test_los_sitios_que_gastan_leen_el_registro_y_no_su_propio_valor(_sin_ajustes):
    from backend.api.services import colector_resultados

    _sin_ajustes["colector_peticiones_dia"] = {"modo": "limite", "valor": 30}
    assert colector_resultados.tope_peticiones_dia() == 30
    _sin_ajustes["colector_peticiones_dia"] = {"modo": "sin_limite"}
    assert colector_resultados.tope_peticiones_dia() >= cuotas.SIN_LIMITE


def test_el_verificador_toma_sus_topes_por_corrida_del_registro(_sin_ajustes):
    from backend.api.services.verificacion import FuenteReal

    _sin_ajustes["livescore_fechas_corrida"] = {"modo": "limite", "valor": 9}
    fuente = FuenteReal(db=None)
    assert fuente.restantes_fechas == 9 and fuente.restante_apif == 5
    assert FuenteReal(db=None, tope_apif=1, tope_fechas=2).restantes_fechas == 2             # un valor explícito (pruebas, llamadas puntuales) sigue mandando


# ───────────────────────────────────────── «sin límite» no apaga la vigilancia (AUT-38)
def test_con_sin_limite_el_coordinador_sigue_avisando_de_la_cuota_baja_y_agotada(_sin_ajustes):
    """El tope es lo que el sistema se permite gastar; el aviso mira lo que la fuente dice que le queda. No dependen uno del otro."""
    from backend.api.services import ops_coordinador as oc
    from test_ops_coordinador import sana

    for clave in ("odds_refresco_dia", "colector_peticiones_dia", "apif_referencia_dia"):
        _sin_ajustes[clave] = {"modo": "sin_limite"}
    h = oc.evaluar(sana(cuotas={"livescore6": {"restante": 4, "limite": 100, "agotada": False}, "api-football": {"restante": 0, "limite": None, "agotada": True}}))
    por_clave = {x.clave: x.nivel for x in h}
    assert por_clave == {"cuota:livescore6": "critico", "cuota:api-football": "critico"}


def test_con_sin_limite_un_proveedor_de_ia_que_responde_402_se_aparta_igual(monkeypatch, _sin_ajustes):
    import asyncio
    import time

    import httpx

    from backend.api.services import ai_client

    _sin_ajustes["ia_hipotesis_dia"] = {"modo": "sin_limite"}
    _sin_ajustes["ia_hipotesis_ciclo"] = {"modo": "sin_limite"}
    ai_client.reiniciar_enfriamientos()
    monkeypatch.setattr(ai_client, "BACKOFF_REINTENTO_SEGUNDOS", 0)
    for clave in ("GOOGLE_API_KEY", "GROQ_API_KEY", "OLLAMA_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setattr(settings, clave, "")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "fake")
    monkeypatch.setattr(settings, "AI_ROUTING_BOT", "groq")

    async def falso(self, url, **kw):
        return httpx.Response(402, json={"error": "sin creditos"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", falso)
    with pytest.raises(ai_client.AnalisisIAError):
        asyncio.run(ai_client.generar_texto_ia_con_meta("hola"))
    assert ai_client._FUERA_HASTA["groq"] - time.monotonic() > 5 * 3600           # apartado por horas, con los topes de la IA sin límite
    ai_client.reiniciar_enfriamientos()


def test_con_sin_limite_los_circuit_breakers_no_dependen_del_registro_de_topes():
    import inspect

    from backend.api.services import ops_senales

    fuente = inspect.getsource(ops_senales._breakers)
    assert "cuotas" not in fuente.lower().replace("circuit", "")                     # el estado de los breakers no lee `core/cuotas.py`

