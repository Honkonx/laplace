"""sandbox_liga.py — una liga INVENTADA del sandbox, de solo lectura, para probar al agente y al bot sin datos reales (plan 15, `CP-2`).

Apagada por defecto: solo responde si `SANDBOX_LIGA_CSV` apunta a un archivo que `sandbox/laplace_sandbox.py inventar` dejó en `sandbox/salidas/datos/` con procedencia `sintetico`.
Nunca lee datos reales (un archivo con procedencia `real` se rechaza), nunca escribe y todo lo que devuelve va rotulado como ejemplo. Da tres consultas: la tabla, el perfil de un equipo
y el pronóstico de un partido con el mismo modelo del proyecto entrenado SOLO con esa liga inventada."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from backend.api.core.config import settings
from backend.api.ml import datos
from backend.api.ml.laplace import entrenamiento as ent, simulacion

RAIZ = Path(__file__).resolve().parents[3]
CARPETA = (RAIZ / "sandbox" / "salidas" / "datos").resolve()
ROTULO = {"procedencia": "sintetico", "ejemplo": True, "nota": "Liga inventada del sandbox: no es una liga real ni un consejo de apuesta."}


class SandboxLigaNoDisponible(ValueError):
    """La liga inventada no está disponible (apagada, fuera de la carpeta del sandbox, sin procedencia o con datos reales)."""


def activa() -> bool:
    return bool((settings.SANDBOX_LIGA_CSV or "").strip())


def _archivo() -> Path:
    texto = (settings.SANDBOX_LIGA_CSV or "").strip()
    if not texto:
        raise SandboxLigaNoDisponible("la liga inventada del sandbox está apagada (SANDBOX_LIGA_CSV vacío)")
    ruta = Path(texto)
    ruta = (ruta if ruta.is_absolute() else RAIZ / ruta).resolve()
    if CARPETA not in ruta.parents:
        raise SandboxLigaNoDisponible("el archivo debe estar en sandbox/salidas/datos/")
    meta = ruta.with_suffix(".meta.json")
    if not ruta.is_file() or not meta.is_file():
        raise SandboxLigaNoDisponible("falta el archivo de la liga o su .meta.json (créalo con `sandbox/laplace_sandbox.py inventar`)")
    if json.loads(meta.read_text(encoding="utf-8")).get("procedencia") != "sintetico":
        raise SandboxLigaNoDisponible("solo se consultan datos inventados (procedencia sintetico), nunca datos reales")
    return ruta


@lru_cache(maxsize=2)
def _cargada(ruta: str, marca: int) -> dict:
    partidos = simulacion.importar(Path(ruta), "sintetico")
    por_liga = datos.agrupar_por_liga(partidos)
    codigo = sorted(por_liga)[0]
    corte = max(p["dia"] for p in partidos) + 1
    artefacto = ent.entrenar_jerarquico({codigo: por_liga[codigo]}, corte, especializar=False, hiper=ent.HIPERS["g3"], con_goles=True)
    return {"partidos": por_liga[codigo], "liga": codigo, "artefacto": artefacto}


def _liga() -> dict:
    ruta = _archivo()
    return _cargada(str(ruta), ruta.stat().st_mtime_ns)


def _filas(partidos: list[dict]) -> dict[str, dict]:
    t: dict[str, dict] = {}
    for p in partidos:
        for eq, gf, gc, local in ((p["local"], p["gl"], p["gv"], True), (p["visitante"], p["gv"], p["gl"], False)):
            f = t.setdefault(eq, {"equipo": eq, "pj": 0, "g": 0, "e": 0, "p": 0, "gf": 0, "gc": 0, "pts": 0})
            f["pj"] += 1
            f["gf"] += gf
            f["gc"] += gc
            r = "g" if gf > gc else "e" if gf == gc else "p"
            f[r] += 1
            f["pts"] += {"g": 3, "e": 1, "p": 0}[r]
    return t


def tabla() -> dict:
    liga = _liga()
    filas = sorted(_filas(liga["partidos"]).values(), key=lambda f: (-f["pts"], -(f["gf"] - f["gc"]), -f["gf"], f["equipo"]))
    for i, f in enumerate(filas, start=1):
        f["pos"], f["dg"] = i, f["gf"] - f["gc"]
    return {"liga": liga["liga"], "partidos": len(liga["partidos"]), "tabla": filas, **ROTULO}


def _equipo_exacto(liga: dict, nombre: str) -> str:
    equipos = sorted({e for p in liga["partidos"] for e in (p["local"], p["visitante"])})
    for e in equipos:
        if e.casefold() == str(nombre or "").strip().casefold():
            return e
    raise SandboxLigaNoDisponible(f"equipo desconocido en la liga inventada: {nombre!r}; los equipos son: {', '.join(equipos)}")


def equipo(nombre: str) -> dict:
    liga = _liga()
    eq = _equipo_exacto(liga, nombre)
    jugados = sorted((p for p in liga["partidos"] if eq in (p["local"], p["visitante"])), key=lambda p: p["dia"])
    forma = []
    for p in jugados[-5:]:
        a_favor, en_contra = (p["gl"], p["gv"]) if p["local"] == eq else (p["gv"], p["gl"])
        forma.append("G" if a_favor > en_contra else "E" if a_favor == en_contra else "P")
    como_local = [p for p in jugados if p["local"] == eq]
    como_visita = [p for p in jugados if p["visitante"] == eq]
    return {"equipo": eq, "liga": liga["liga"], **{k: v for k, v in _filas(liga["partidos"])[eq].items() if k != "equipo"}, "forma_ultimos_5": forma,
            "local": {"partidos": len(como_local), "gf": sum(p["gl"] for p in como_local), "gc": sum(p["gv"] for p in como_local)},
            "visitante": {"partidos": len(como_visita), "gf": sum(p["gv"] for p in como_visita), "gc": sum(p["gl"] for p in como_visita)}, **ROTULO}


def pronostico(local: str, visitante: str) -> dict:
    liga = _liga()
    a, b = _equipo_exacto(liga, local), _equipo_exacto(liga, visitante)
    if a == b:
        raise SandboxLigaNoDisponible("se necesitan dos equipos distintos")
    r = ent.predecir_liga(liga["artefacto"], liga["liga"], a, b, None)
    if r is None:
        raise SandboxLigaNoDisponible("el modelo no pudo pronosticar este partido")
    p1, px, p2 = (float(x) for x in r["p1x2"])
    marcas = {"local": p1, "empate": px, "visitante": p2}
    return {"local": a, "visitante": b, "liga": liga["liga"], "p1x2": {"local": round(p1, 4), "empate": round(px, 4), "visitante": round(p2, 4)}, "pick": max(marcas, key=marcas.get),
            "goles_esperados": {"local": round(float(r["lambdas"][0]), 3), "visitante": round(float(r["lambdas"][1]), 3)}, "entrenado_con": "solo esta liga inventada", **ROTULO}


def consultar(accion: str, argumentos: dict) -> dict:
    """Punto único para el agente: `tabla`, `equipo` o `pronostico`. Devuelve `ok: False` con el motivo en vez de lanzar."""
    try:
        if accion == "tabla":
            return {"ok": True, **tabla()}
        if accion == "equipo":
            return {"ok": True, **equipo(argumentos.get("equipo", ""))}
        if accion == "pronostico":
            return {"ok": True, **pronostico(argumentos.get("local", ""), argumentos.get("visitante", ""))}
        return {"ok": False, "motivo": f"acción desconocida: {accion!r} (usa tabla, equipo o pronostico)"}
    except SandboxLigaNoDisponible as exc:
        return {"ok": False, "motivo": str(exc)}
