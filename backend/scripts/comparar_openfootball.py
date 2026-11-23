"""backend/scripts/comparar_openfootball.py — informe de discrepancias entre la fuente abierta (openfootball, CC0) y los resultados propios (plan B, MD-2).

Compara, por liga y temporada, los partidos con resultado de `openfootball/football.json` (archivos JSON ya descargados) con la capa propia: el histórico
(`partidos.csv.gz`) y la capa «actual» (`resultados_actuales.csv.gz`). Cruza por fecha (±1 día, por la zona horaria) y por parecido de los nombres de los dos
equipos; clasifica cada partido de la fuente abierta como coincide, difiere en el marcador, o no aparece en la capa propia.
No descarga nada ni escribe en la base: lee archivos locales. La descarga se hizo con `curl` a raw.githubusercontent.com (10 a 15 archivos pequeños).

Uso:  python backend/scripts/comparar_openfootball.py --carpeta .qa/openfootball [--salida informe.json]
"""
from __future__ import annotations

import argparse
import csv
import difflib
import gzip
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HISTORICO = REPO / "backend" / "data" / "datos" / "football-data" / "partidos.csv.gz"
ACTUAL = REPO / "backend" / "data" / "datos" / "actual" / "resultados_actuales.csv.gz"
LIGAS = {"en.1": "E0", "es.1": "SP1", "it.1": "I1", "de.1": "D1", "fr.1": "F1"}
RUIDO = {"fc", "afc", "cf", "ac", "as", "us", "sc", "ssc", "fsv", "vfb", "vfl", "rb", "sv", "tsg", "1", "09", "04", "05", "98", "ca", "ud", "rc", "rcd", "ogc", "osc", "stade", "de", "club", "calcio", "1899"}
UMBRAL = 0.60


def normalizar(nombre: str) -> str:
    t = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    return " ".join(p for p in re.split(r"[^a-z0-9]+", t) if p and p not in RUIDO)


def parecido(a: str, b: str) -> float:
    na, nb = normalizar(a), normalizar(b)
    if not na or not nb:
        return 0.0
    base = difflib.SequenceMatcher(None, na, nb).ratio()
    if na in nb or nb in na:
        base = max(base, 0.9)
    return base


def cargar_propios(codigos: set[str]) -> dict[tuple[str, str], list[dict]]:
    """(liga, temporada) -> partidos con resultado de la capa propia (histórico y actual, sin duplicar)."""
    salida: dict[tuple[str, str], dict[tuple, dict]] = defaultdict(dict)
    for ruta in (HISTORICO, ACTUAL):
        with gzip.open(ruta, "rt", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r["liga_codigo"] not in codigos or r["goles_local"] in ("", None):
                    continue
                clave = (r["fecha"], r["local"], r["visitante"])
                salida[(r["liga_codigo"], r["temporada"])][clave] = {
                    "fecha": date.fromisoformat(r["fecha"]), "local": r["local"], "visitante": r["visitante"],
                    "gl": int(float(r["goles_local"])), "gv": int(float(r["goles_visitante"])), "capa": ruta.name}
    return {k: list(v.values()) for k, v in salida.items()}


def cargar_abierta(carpeta: Path) -> dict[tuple[str, str], list[dict]]:
    salida = {}
    for ruta in sorted(carpeta.glob("*.json")):
        temporada, liga = ruta.stem.split("_", 1)
        if liga not in LIGAS:
            continue
        a, b = temporada.split("-")
        partidos = []
        for m in json.loads(ruta.read_text(encoding="utf-8"))["matches"]:
            marcador = m.get("score")
            ft = marcador.get("ft") if isinstance(marcador, dict) else None   # sin jugar: ausente o lista vacia
            if ft:
                partidos.append({"fecha": date.fromisoformat(m["date"]), "local": m["team1"], "visitante": m["team2"], "gl": ft[0], "gv": ft[1]})
        salida[(LIGAS[liga], f"{a}/{int(a[:2] + b) if len(b) == 2 else b}")] = partidos
    return salida


def buscar(p: dict, candidatos: list[dict]) -> tuple[dict | None, float]:
    mejor, nota = None, 0.0
    for c in candidatos:
        if abs((c["fecha"] - p["fecha"]).days) > 1:
            continue
        s1, s2 = parecido(p["local"], c["local"]), parecido(p["visitante"], c["visitante"])
        if min(s1, s2) >= UMBRAL and s1 + s2 > nota:
            mejor, nota = c, s1 + s2
    return mejor, nota


def segunda_pasada(p: dict, libres: list[dict]) -> dict | None:
    """Emparejamiento por fecha (±1 día) y marcador cuando los nombres no alcanzan el umbral en los dos equipos (variantes como «Gladbach»): basta que uno de los
    dos equipos se parezca y el otro tenga algo en común. Se cuenta aparte para no ocultar un error de nombres como si fuera un dato distinto."""
    mejor, nota = None, 0.0
    for c in libres:
        if abs((c["fecha"] - p["fecha"]).days) > 1 or (c["gl"], c["gv"]) != (p["gl"], p["gv"]):
            continue
        s1, s2 = parecido(p["local"], c["local"]), parecido(p["visitante"], c["visitante"])
        if max(s1, s2) >= UMBRAL and min(s1, s2) >= 0.2 and s1 + s2 > nota:
            mejor, nota = c, s1 + s2
    return mejor


def comparar(abierta: dict, propia: dict) -> dict:
    filas = []
    for (liga, temporada), partidos in sorted(abierta.items()):
        base = propia.get((liga, temporada), [])
        por_dia: dict[date, list[dict]] = defaultdict(list)
        for c in base:
            for delta in (-1, 0, 1):
                por_dia[c["fecha"] + timedelta(days=delta)].append(c)
        coinciden = difieren = variante_de_nombre = 0
        ejemplos: list[dict] = []
        usados: set[int] = set()
        pendientes = []
        for p in partidos:
            c, _ = buscar(p, [x for x in por_dia.get(p["fecha"], []) if id(x) not in usados])
            if c is None:
                pendientes.append(p)
                continue
            usados.add(id(c))
            if (c["gl"], c["gv"]) == (p["gl"], p["gv"]):
                coinciden += 1
            else:
                difieren += 1
                if len(ejemplos) < 5:
                    ejemplos.append({"fecha": str(p["fecha"]), "abierta": f'{p["local"]} {p["gl"]}-{p["gv"]} {p["visitante"]}', "propia": f'{c["local"]} {c["gl"]}-{c["gv"]} {c["visitante"]}'})
        sin_par = []
        for p in pendientes:
            c = segunda_pasada(p, [x for x in por_dia.get(p["fecha"], []) if id(x) not in usados])
            if c is None:
                sin_par.append(p)
            else:
                usados.add(id(c))
                variante_de_nombre += 1
        desde, hasta = (min(p["fecha"] for p in partidos), max(p["fecha"] for p in partidos)) if partidos else (None, None)
        solo_propios = [c for c in base if desde and desde <= c["fecha"] <= hasta and id(c) not in usados]
        n = len(partidos)
        filas.append({"liga": liga, "temporada": temporada, "partidos_fuente_abierta": n, "coinciden": coinciden, "coinciden_con_nombre_distinto": variante_de_nombre,
                      "difieren_marcador": difieren, "sin_par_en_la_capa_propia": len(sin_par), "solo_en_la_capa_propia": len(solo_propios),
                      "fraccion_que_difiere": round((difieren + len(sin_par)) / n, 4) if n else None,
                      "ejemplos_de_diferencia": ejemplos + [{"sin_par_abierta": f'{p["fecha"]} {p["local"]} {p["gl"]}-{p["gv"]} {p["visitante"]}'} for p in sin_par[:3]]})
    campos = ("partidos_fuente_abierta", "coinciden", "coinciden_con_nombre_distinto", "difieren_marcador", "sin_par_en_la_capa_propia", "solo_en_la_capa_propia")
    tot = {k: sum(f[k] for f in filas) for k in campos}
    tot["fraccion_que_difiere"] = round((tot["difieren_marcador"] + tot["sin_par_en_la_capa_propia"]) / max(tot["partidos_fuente_abierta"], 1), 4)
    cruzados = tot["coinciden"] + tot["coinciden_con_nombre_distinto"] + tot["difieren_marcador"]
    tot["fraccion_difiere_solo_en_marcador"] = round(tot["difieren_marcador"] / max(cruzados, 1), 4)
    return {"umbral_parecido_de_nombres": UMBRAL, "por_liga_y_temporada": filas, "total": tot}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--carpeta", type=Path, required=True)
    ap.add_argument("--salida", type=Path)
    args = ap.parse_args()
    informe = comparar(cargar_abierta(args.carpeta), cargar_propios(set(LIGAS.values())))
    texto = json.dumps(informe, indent=1, ensure_ascii=False)
    if args.salida:
        args.salida.write_text(texto, encoding="utf-8")
    print(json.dumps(informe["total"], indent=1))


if __name__ == "__main__":
    main()
