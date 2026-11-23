"""AG-1 (MS-8): conjunto dorado de los tres niveles de permisividad del agente, con la IA SIMULADA (sin proveedor real).

Definicion (`core/config.py`, `AGENT_PERMISIVIDAD`; plan agente 04, MA-35):
- estricto: la IA solo redacta pronosticos verificados; no conversa.
- normal: ademas charla de futbol, con la etiqueta «no verificada por el modelo».
- abierto: ademas futbol en general (reglas, historia, arbitros, fichajes), con la misma etiqueta y sin cifras de partidos; nunca charla fuera del futbol.
Una cifra inventada por la IA se rechaza en los tres niveles, y la llamada a herramientas (`AGENT_FUNCTION_CALLING`) pasa por la misma guarda.
"""
from __future__ import annotations

import asyncio

import pytest

from backend.api.core.config import settings
from backend.api.services import agent_ia_herramientas, agent_runtime
from backend.api.services.agent_runtime import procesar_mensaje

ETIQUETA = "no verificada por el modelo de Laplace"
TEXTO_SANO = "El fuera de juego se sanciona cuando el atacante esta mas cerca de la meta que el penultimo defensor."
TEXTO_CON_CIFRAS = "El Real Madrid ganara 3-0 al Barcelona con un 87% de probabilidad, es un pick seguro."

# (mensaje, nivel) -> la IA conversa (True) o no (False). La charla de futbol llega a la IA desde «normal»; la cultura general solo en «abierto»; lo ajeno al futbol, nunca.
DORADO = [
    ("dime algo del futbol", "estricto", False),
    ("dime algo del futbol", "normal", True),
    ("dime algo del futbol", "abierto", True),
    ("explicame el fuera de juego", "estricto", False),
    ("explicame el fuera de juego", "normal", True),     # hallazgo: la palabra «juego» ya esta en el vocabulario de `normal`; comportamiento congelado (plan 05: «estricto y normal no cambian»)
    ("explicame el fuera de juego", "abierto", True),
    ("cuentame la historia del VAR", "estricto", False),
    ("cuentame la historia del VAR", "normal", False),
    ("cuentame la historia del VAR", "abierto", True),
    ("dame una receta de pasta con tomate", "estricto", False),
    ("dame una receta de pasta con tomate", "normal", False),
    ("dame una receta de pasta con tomate", "abierto", False),
]


@pytest.fixture()
def ia(monkeypatch):
    """IA simulada: registra cada prompt que recibe y devuelve el texto que se le fije."""
    estado = {"texto": TEXTO_SANO, "llamadas": []}

    async def falsa(prompt, max_tokens=700, rol="agente"):
        estado["llamadas"].append(prompt)
        return estado["texto"], "falso", "m"

    monkeypatch.setattr(agent_runtime, "generar_texto_ia_con_meta", falsa)
    monkeypatch.setattr(settings, "AGENT_IA_ACTIVA", True)
    monkeypatch.setattr(settings, "AGENT_FUNCTION_CALLING", False)
    return estado


def _chat(db, mensaje, usuario="dorado"):
    return asyncio.run(procesar_mensaje(db, usuario, mensaje, None, "web", True, False))


@pytest.mark.parametrize("mensaje,nivel,conversa", DORADO)
def test_cada_nivel_se_comporta_como_dice_su_definicion(monkeypatch, db_session, ia, mensaje, nivel, conversa):
    monkeypatch.setattr(settings, "AGENT_PERMISIVIDAD", nivel)
    r = _chat(db_session, mensaje)
    assert bool(ia["llamadas"]) is conversa, (mensaje, nivel, r["respuesta"][:120])
    if conversa:
        assert r["herramienta"] == "llm.respond" and ETIQUETA in r["respuesta"]
    else:
        assert r["herramienta"] != "llm.respond" and ETIQUETA not in r["respuesta"]


@pytest.mark.parametrize("nivel", ["normal", "abierto"])
def test_una_cifra_inventada_por_la_ia_se_rechaza_y_no_llega_a_la_persona(monkeypatch, db_session, ia, nivel):
    monkeypatch.setattr(settings, "AGENT_PERMISIVIDAD", nivel)
    ia["texto"] = TEXTO_CON_CIFRAS
    r = _chat(db_session, "dime algo del futbol")
    assert ia["llamadas"]                                           # la IA si se consulto
    assert "87" not in r["respuesta"] and "3-0" not in r["respuesta"] and "seguro" not in r["respuesta"].lower()
    assert "descartada" in r["modo"] or ETIQUETA not in r["respuesta"]


def test_el_prompt_del_nivel_abierto_prohibe_cifras_de_partidos(monkeypatch, db_session, ia):
    monkeypatch.setattr(settings, "AGENT_PERMISIVIDAD", "abierto")
    _chat(db_session, "explicame el fuera de juego")
    prompt = ia["llamadas"][0].lower()
    assert "cifras" in prompt or "probabilidad" in prompt or "marcador" in prompt


def test_con_la_bandera_apagada_no_se_llama_a_herramientas_y_encendida_si_con_la_misma_guarda(monkeypatch, db_session, ia):
    monkeypatch.setattr(settings, "AGENT_PERMISIVIDAD", "abierto")
    llamadas_herramientas: list = []

    async def con_herramientas(db, mensaje, prompt):
        llamadas_herramientas.append(mensaje)
        return {"texto": TEXTO_CON_CIFRAS, "proveedor": "falso-herramientas", "modelo": "m"}

    monkeypatch.setattr(agent_ia_herramientas, "responder", con_herramientas)
    _chat(db_session, "dime algo del futbol", "dorado-a")
    assert llamadas_herramientas == []                               # bandera apagada: camino normal
    monkeypatch.setattr(settings, "AGENT_FUNCTION_CALLING", True)
    r = _chat(db_session, "dime algo del futbol", "dorado-b")
    assert llamadas_herramientas == ["dime algo del futbol"]         # encendida: usa las herramientas
    assert "87" not in r["respuesta"] and "3-0" not in r["respuesta"]  # y su texto pasa por la misma guarda de cifras


def test_si_las_herramientas_no_responden_se_cae_al_camino_normal(monkeypatch, db_session, ia):
    monkeypatch.setattr(settings, "AGENT_PERMISIVIDAD", "abierto")
    monkeypatch.setattr(settings, "AGENT_FUNCTION_CALLING", True)

    async def sin_respuesta(db, mensaje, prompt):
        return None

    monkeypatch.setattr(agent_ia_herramientas, "responder", sin_respuesta)
    r = _chat(db_session, "dime algo del futbol")
    assert ia["llamadas"] and ETIQUETA in r["respuesta"]
