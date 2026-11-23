"""La liga inventada del sandbox consultable por el agente (plan 15, `CP-2`, antes `SB-7`): tabla, perfil de equipo y pronóstico, apagada por defecto y sin datos reales.

Se recorre la herramienta real `sandbox.liga` del agente (`ejecutar_herramienta_deportiva`) sobre un CSV que escribe el propio sandbox; los valores esperados salen de leer ese CSV aparte, con bucles directos."""
from __future__ import annotations

import asyncio
import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from backend.api.core.config import settings
from backend.api.services import agent_tools, sandbox_liga

RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("laplace_sandbox", RAIZ / "sandbox" / "laplace_sandbox.py")
sb = importlib.util.module_from_spec(_spec)
sys.modules["laplace_sandbox"] = sb
_spec.loader.exec_module(sb)


def _herramienta(argumentos: dict) -> dict:
    return asyncio.run(agent_tools.ejecutar_herramienta_deportiva("sandbox.liga", argumentos))


@pytest.fixture()
def liga(tmp_path, monkeypatch):
    carpeta = tmp_path / "datos"
    monkeypatch.setattr(sandbox_liga, "CARPETA", carpeta.resolve())
    partidos, _ = sb.inventar_partidos("dominante", 5, 8, 3)
    ruta = carpeta / "dominante_s5.csv"
    sb.escribir_csv(partidos, ruta, "sintetico")
    monkeypatch.setattr(settings, "SANDBOX_LIGA_CSV", str(ruta))
    sandbox_liga._cargada.cache_clear()
    return ruta


def _filas_del_csv(ruta: Path) -> list[dict]:
    with open(ruta, encoding="utf-8", newline="") as f:
        return [{**r, "gl": int(r["gl"]), "gv": int(r["gv"])} for r in csv.DictReader(f)]


# ---------------------------------------------------------------- apagada por defecto y sin datos reales
def test_apagada_por_defecto_no_aparece_en_el_catalogo_y_responde_con_el_motivo(monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_LIGA_CSV", "")
    assert "sandbox.liga" not in {t["name"] for t in agent_tools.listar_herramientas_deportivas(es_admin=False)}
    r = _herramienta({"accion": "tabla"})
    assert r["ok"] is False and "apagada" in r["motivo"] and r["tool"] == "sandbox.liga"


def test_con_la_liga_activada_aparece_en_el_catalogo_para_cualquier_persona(liga):
    assert "sandbox.liga" in {t["name"] for t in agent_tools.listar_herramientas_deportivas(es_admin=False)}


def test_un_archivo_con_datos_reales_o_fuera_de_la_carpeta_del_sandbox_se_rechaza(liga, tmp_path, monkeypatch):
    liga.with_suffix(".meta.json").write_text(json.dumps({"procedencia": "real"}), encoding="utf-8")
    r = _herramienta({"accion": "tabla"})
    assert r["ok"] is False and "nunca datos reales" in r["motivo"]
    afuera = tmp_path / "afuera.csv"
    afuera.write_text(liga.read_text(encoding="utf-8"), encoding="utf-8")
    afuera.with_suffix(".meta.json").write_text(json.dumps({"procedencia": "sintetico"}), encoding="utf-8")
    monkeypatch.setattr(settings, "SANDBOX_LIGA_CSV", str(afuera))
    r = _herramienta({"accion": "tabla"})
    assert r["ok"] is False and "sandbox/salidas/datos" in r["motivo"]
    monkeypatch.setattr(settings, "SANDBOX_LIGA_CSV", str(liga.parent / ".." / "afuera.csv"))
    assert _herramienta({"accion": "tabla"})["ok"] is False             # una ruta con .. tampoco entra


# ---------------------------------------------------------------- las tres consultas, contra un cálculo independiente
def test_la_tabla_coincide_con_el_cálculo_directo_sobre_el_csv(liga):
    r = _herramienta({"accion": "tabla"})
    assert r["ok"] is True and r["procedencia"] == "sintetico" and r["ejemplo"] is True
    pts: dict[str, list[int]] = {}
    for f in _filas_del_csv(liga):
        for eq, gf, gc in ((f["local"], f["gl"], f["gv"]), (f["visitante"], f["gv"], f["gl"])):
            x = pts.setdefault(eq, [0, 0, 0])      # puntos, goles a favor, en contra
            x[0] += 3 if gf > gc else 1 if gf == gc else 0
            x[1] += gf
            x[2] += gc
    esperado = sorted(pts, key=lambda e: (-pts[e][0], -(pts[e][1] - pts[e][2]), -pts[e][1], e))
    assert [f["equipo"] for f in r["tabla"]] == esperado
    assert all(f["pts"] == pts[f["equipo"]][0] and f["gf"] == pts[f["equipo"]][1] and f["gc"] == pts[f["equipo"]][2] for f in r["tabla"])
    assert [f["pos"] for f in r["tabla"]] == list(range(1, len(esperado) + 1))


def test_el_perfil_de_un_equipo_coincide_con_el_calculo_directo_y_acepta_minusculas(liga):
    lider = _herramienta({"accion": "tabla"})["tabla"][0]["equipo"]
    r = _herramienta({"accion": "equipo", "equipo": lider.upper()})
    assert r["ok"] is True and r["equipo"] == lider
    mios = [f for f in _filas_del_csv(liga) if lider in (f["local"], f["visitante"])]
    assert r["pj"] == len(mios) and r["gf"] == sum(f["gl"] if f["local"] == lider else f["gv"] for f in mios)
    assert r["local"]["partidos"] + r["visitante"]["partidos"] == r["pj"] and len(r["forma_ultimos_5"]) == 5 and set(r["forma_ultimos_5"]) <= {"G", "E", "P"}


def test_el_pronostico_suma_uno_es_estable_y_el_lider_supera_al_ultimo(liga):
    t = _herramienta({"accion": "tabla"})["tabla"]
    lider, ultimo = t[0]["equipo"], t[-1]["equipo"]
    a = _herramienta({"accion": "pronostico", "local": lider, "visitante": ultimo})
    b = _herramienta({"accion": "pronostico", "local": lider, "visitante": ultimo})
    assert a == b and a["ok"] is True and a["ejemplo"] is True and a["entrenado_con"] == "solo esta liga inventada"
    p = a["p1x2"]
    assert abs(p["local"] + p["empate"] + p["visitante"] - 1) < 1e-3 and p["local"] > p["visitante"] and a["pick"] == "local"
    assert a["goles_esperados"]["local"] > a["goles_esperados"]["visitante"] > 0


def test_equipos_desconocidos_accion_invalida_y_mismo_equipo_dan_ok_falso_con_el_motivo(liga):
    assert "equipo desconocido" in _herramienta({"accion": "equipo", "equipo": "Real Madrid"})["motivo"]
    assert "Club" in _herramienta({"accion": "equipo", "equipo": "Real Madrid"})["motivo"]          # ofrece los equipos que sí existen
    assert "acción desconocida" in _herramienta({"accion": "borrar"})["motivo"]
    equipo = _herramienta({"accion": "tabla"})["tabla"][0]["equipo"]
    assert "dos equipos distintos" in _herramienta({"accion": "pronostico", "local": equipo, "visitante": equipo})["motivo"]


def test_consultar_la_liga_inventada_no_cambia_el_archivo(liga):
    antes = liga.read_bytes()
    _herramienta({"accion": "tabla"})
    _herramienta({"accion": "pronostico", "local": _herramienta({"accion": "tabla"})["tabla"][0]["equipo"], "visitante": _herramienta({"accion": "tabla"})["tabla"][-1]["equipo"]})
    assert liga.read_bytes() == antes
