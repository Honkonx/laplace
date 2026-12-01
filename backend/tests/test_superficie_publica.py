"""SEC-1: la superficie de rutas del backend y del agente está fijada por una prueba.

Una ruta nueva, una que cambia de tipo (por ejemplo de sesión a pública), una pública sin límite de peticiones o una pública sin justificar en
`docs/backend/SUPERFICIE_PUBLICA.md` hace fallar la suite. Para aceptar un cambio a propósito: `python backend/scripts/generar_superficie.py` y se
justifica en el documento. Origen: dos hallazgos de seguridad sobre el mismo endpoint el 2026-11-18 (una ruta pública mostraba pronósticos antes de tiempo).
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
JSON = RAIZ / "backend" / "tests" / "superficie_publica.json"
DOC = RAIZ / "docs" / "backend" / "SUPERFICIE_PUBLICA.md"
PUBLICOS = ("publica", "publica_con_sesion_opcional")
# Públicas sin límite de peticiones a propósito: devuelven una constante o un texto fijo, sin base ni red.
SIN_LIMITE_JUSTIFICADO = {
    ("agente", "GET", "/health"), ("agente", "GET", "/capabilities"),
    ("backend", "GET", "/api/v1/health"), ("backend", "GET", "/capabilities"), ("backend", "GET", "/api/v1/ml/tools"),
}


def _calcular() -> list[dict]:
    spec = importlib.util.spec_from_file_location("generar_superficie", RAIZ / "backend" / "scripts" / "generar_superficie.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.calcular()


@pytest.fixture(scope="module")
def actual() -> list[dict]:
    return _calcular()


def test_la_superficie_coincide_con_el_archivo_fijado(actual):
    guardado = {(f["servicio"], f["metodo"], f["ruta"]): f for f in json.loads(JSON.read_text(encoding="utf-8"))["rutas"]}
    ahora = {(f["servicio"], f["metodo"], f["ruta"]): f for f in actual}
    nuevas = sorted(set(ahora) - set(guardado))
    ya_no_estan = sorted(set(guardado) - set(ahora))
    cambiadas = sorted(k for k in set(ahora) & set(guardado) if (ahora[k]["tipo"], ahora[k]["limite"]) != (guardado[k]["tipo"], guardado[k]["limite"]))
    assert not (nuevas or ya_no_estan or cambiadas), (
        f"La superficie de rutas cambió. Nuevas: {nuevas}. Ya no están: {ya_no_estan}. Cambiaron de tipo o de límite: {cambiadas}. "
        "Si es a propósito: python backend/scripts/generar_superficie.py y justifica las públicas en docs/backend/SUPERFICIE_PUBLICA.md.")


def test_toda_ruta_publica_tiene_limite_de_peticiones_salvo_las_constantes(actual):
    sin_limite = [(f["servicio"], f["metodo"], f["ruta"]) for f in actual
                  if f["tipo"] in PUBLICOS and not f["limite"] and (f["servicio"], f["metodo"], f["ruta"]) not in SIN_LIMITE_JUSTIFICADO]
    assert sin_limite == [], f"Rutas públicas sin límite de peticiones (añade @limitar o justifícala aquí): {sin_limite}"


def test_toda_ruta_publica_esta_justificada_en_el_documento(actual):
    texto = DOC.read_text(encoding="utf-8")
    sin_justificar = sorted({f["ruta"] for f in actual if f["tipo"] in PUBLICOS and f["ruta"] not in texto})
    assert sin_justificar == [], f"Rutas públicas que no figuran en docs/backend/SUPERFICIE_PUBLICA.md: {sin_justificar}"


def test_lo_que_escribe_o_calcula_el_producto_no_es_publico_sin_limite(actual):
    """Las rutas de análisis, de administración y del agente nunca deben volverse públicas por descuido."""
    por_ruta = {(f["servicio"], f["metodo"], f["ruta"]): f["tipo"] for f in actual}
    assert por_ruta[("backend", "POST", "/api/v1/analisis")] == "admin"
    assert por_ruta[("backend", "GET", "/api/v1/analisis/{partido_id}")] == "admin"
    assert por_ruta[("backend", "GET", "/api/v1/simulador/{liga_slug}")] == "sesion_con_plan"
    assert not [k for k, tipo in por_ruta.items() if k[2].startswith("/api/v1/admin") and tipo != "admin"]
    assert not [k for k, tipo in por_ruta.items() if k[0] == "agente" and k[2].startswith("/api/v1/agent") and tipo in PUBLICOS]


def test_la_superficie_no_depende_de_que_la_web_este_compilada():
    """Sin `frontend/dist` la raíz es una página fija que explica cómo agregar la web; con él, la sirve la web. Ninguna de las dos es una ruta de la API y no se cuentan: un clon limpio no trae `dist`."""
    assert not [f for f in _calcular() if f["servicio"] == "backend" and f["ruta"] in {"/", "/*"}]

