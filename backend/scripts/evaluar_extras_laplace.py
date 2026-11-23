"""backend/scripts/evaluar_extras_laplace.py — mide variables EXTRA del modelo Laplace con la puerta común del plan B (MP-7, MP-8, MD-10).

Para cada variable: se reconstruye el estado partido a partido por liga SIN ver el futuro (el del modelo vigente + el calculador de la variable); en desarrollo (antes de 2023-07-01) se
entrena la regresión logística con y sin la variable sobre la MISMA muestra; en prueba (2023-07-01 a 2025-07-01, el tramo que decide) se compara pareado: log loss y RPS, z, consistencia por
semestre y ligas que mejoran. El tramo reservado (desde 2025-07-01) se reporta aparte y no decide. Veredicto: «aceptada en sombra» solo si mejora ≥ 0,001 de log loss con z ≤ −3 y en al
menos 3 de 4 semestres; si no, «rechazada».

Uso:  python backend/scripts/evaluar_extras_laplace.py [--variantes descanso_congestion localia_contraida pi_ratings] [--salida ruta.json]
Escribe `backend/data/resultados/evaluacion_extras_laplace.json`. Solo lee los CSV históricos y el modelo vigente; no toca la base.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from backend.api.ml import datos  # noqa: E402
from backend.api.ml.datos import CORTE_RESERVADO  # noqa: E402
from backend.api.ml.laplace import entrenamiento as ent, registro  # noqa: E402
from backend.api.ml.laplace.extras_experimentales import CALCULADORES  # noqa: E402

SALIDA = RAIZ / "backend" / "data" / "resultados" / "evaluacion_extras_laplace.json"
CORTE_PRUEBA = date(2023, 7, 1).toordinal()
CLASES = ("H", "D", "A")
MUESTRA_ENTRENAMIENTO, EPOCAS, SEMILLA = 30_000, 150, 11
MEJORA_MINIMA, Z_MINIMO, SEMESTRES_MINIMOS, DIAS_SEMESTRE = 0.001, 3.0, 3, 182


def _rps(p: tuple[float, float, float], r: str) -> float:
    o = [1.0 if r == c else 0.0 for c in CLASES]
    return sum((sum(p[: i + 1]) - sum(o[: i + 1])) ** 2 for i in range(2)) / 2


def _logloss(p: tuple[float, float, float], r: str) -> float:
    return -math.log(max(p[CLASES.index(r)], 1e-9))


def construir_filas(por_liga: dict, ligas: list[str], hiper: dict, nombres: list[str]) -> list[dict]:
    """Una fila por partido: variables base del modelo vigente y las de cada calculador, todas con el estado de ANTES del partido."""
    filas = []
    for codigo in ligas:
        estado = ent.EstadoLiga(k_elo=hiper.get("k_elo", ent.K_ELO), alfa=hiper.get("alfa", ent.ALFA_GOLES), extras=tuple(hiper.get("extras", ())))
        calc = {n: CALCULADORES[n]() for n in nombres}
        jugados: dict[str, int] = {}
        for p in sorted(por_liga[codigo], key=lambda x: (x["dia"], x["local"])):
            pocos = min(jugados.get(p["local"], 0), jugados.get(p["visitante"], 0)) < 20
            filas.append({"liga": codigo, "dia": p["dia"], "y": p["resultado"], "base": estado.features(p["local"], p["visitante"]), "extra": {n: c.antes(p) for n, c in calc.items()}, "pocos": pocos})
            estado.actualizar(p["local"], p["visitante"], p["gl"], p["gv"], ent.tiros_de(p))
            jugados[p["local"]], jugados[p["visitante"]] = jugados.get(p["local"], 0) + 1, jugados.get(p["visitante"], 0) + 1
            for c in calc.values():
                c.despues(p)
    return filas


def _z(d: list[float]) -> float | None:
    if len(d) < 2:
        return None
    m = sum(d) / len(d)
    ee = (sum((x - m) ** 2 for x in d) / (len(d) - 1)) ** 0.5 / math.sqrt(len(d))
    return round(m / ee, 2) if ee else None


def comparar_en(filas: list[dict], nombre: str, pesos_b: list, pesos_v: list, tasa: dict | None = None) -> dict:
    d_ll, d_rps, por_liga, por_semestre, d_rps_pocos, ll_tasa = [], [], {}, {}, [], []
    ll_b = ll_v = 0.0
    for f in filas:
        pb = ent.probs_lineal(pesos_b, f["base"])
        pv = ent.probs_lineal(pesos_v, f["base"] + f["extra"][nombre])
        a, b = _logloss(pv, f["y"]), _logloss(pb, f["y"])
        d_ll.append(a - b)
        d_rps.append(_rps(pv, f["y"]) - _rps(pb, f["y"]))
        if f.get("pocos"):
            d_rps_pocos.append(d_rps[-1])
        if tasa and f["liga"] in tasa:
            ll_tasa.append(_logloss(tasa[f["liga"]], f["y"]))
        ll_b, ll_v = ll_b + b, ll_v + a
        por_liga.setdefault(f["liga"], []).append(a - b)
        por_semestre.setdefault((f["dia"] - CORTE_PRUEBA) // DIAS_SEMESTRE, []).append(a - b)
    n = len(filas)
    if not n:
        return {"n": 0}
    semestres = {int(k): round(sum(v) / len(v), 5) for k, v in sorted(por_semestre.items())}
    return {"n": n, "log_loss_base": round(ll_b / n, 5), "log_loss_variante": round(ll_v / n, 5), "dif_log_loss": round(sum(d_ll) / n, 5), "z_log_loss": _z(d_ll),
            "dif_rps": round(sum(d_rps) / n, 5), "z_rps": _z(d_rps), "ligas_que_mejoran": f"{sum(1 for v in por_liga.values() if sum(v) < 0)} de {len(por_liga)}",
            "dif_por_semestre": semestres, "semestres_que_mejoran": f"{sum(1 for v in semestres.values() if v < 0)}/{len(semestres)}",
            "dif_rps_equipos_con_menos_de_20_partidos": {"n": len(d_rps_pocos), "valor": round(sum(d_rps_pocos) / len(d_rps_pocos), 5) if d_rps_pocos else None},
            "log_loss_tasa_base": round(sum(ll_tasa) / len(ll_tasa), 5) if ll_tasa else None}


def veredicto(r: dict) -> str:
    sem = r.get("dif_por_semestre", {})
    mejoran = sum(1 for v in sem.values() if v < 0)
    if r.get("n") and r["dif_log_loss"] <= -MEJORA_MINIMA and (r["z_log_loss"] or 0) <= -Z_MINIMO and mejoran >= min(SEMESTRES_MINIMOS, len(sem)):
        return "aceptada en sombra"
    return "rechazada"


def correlacion(filas: list[dict], nombre: str, indice_dif_elo: int = 1) -> list[float | None]:
    """Correlación de cada variable extra con `dif_elo` en desarrollo: cuánto del extra ya lo dice el Elo."""
    import numpy as np

    elo = np.array([f["base"][indice_dif_elo] for f in filas])
    salida = []
    for j in range(len(filas[0]["extra"][nombre])):
        v = np.array([f["extra"][nombre][j] for f in filas])
        salida.append(round(float(np.corrcoef(elo, v)[0, 1]), 3) if v.std() > 0 and elo.std() > 0 else None)
    return salida


def ajustar_coeficientes_xg(por_liga: dict, ligas: list[str]) -> dict:
    """Goles de un equipo ~ tiros fuera de puerta + tiros a puerta, por mínimos cuadrados, SOLO con partidos de desarrollo con tiros completos."""
    import numpy as np

    from backend.api.ml.laplace import extras_experimentales as ex

    filas, y = [], []
    for c in ligas:
        for p in por_liga[c]:
            if p["dia"] < CORTE_PRUEBA and None not in (p.get("tl"), p.get("tv"), p.get("al"), p.get("av")):
                for tiros, puerta, goles in ((p["tl"], p["al"], p["gl"]), (p["tv"], p["av"], p["gv"])):
                    filas.append([max(tiros - puerta, 0.0), puerta])
                    y.append(goles)
    coef, *_ = np.linalg.lstsq(np.array(filas), np.array(y, dtype=float), rcond=None)
    ex.COEF_XG.update(fuera=float(coef[0]), puerta=float(coef[1]))
    return {"fuera": round(float(coef[0]), 4), "puerta": round(float(coef[1]), 4), "n_equipo_partido": len(y)}


def tasa_base_por_liga(filas: list[dict]) -> dict[str, tuple[float, float, float]]:
    conteo: dict[str, list[int]] = {}
    for f in filas:
        c = conteo.setdefault(f["liga"], [0, 0, 0])
        c[CLASES.index(f["y"])] += 1
    return {liga: tuple(x / sum(c) for x in c) for liga, c in conteo.items() if sum(c) >= 100}  # type: ignore[misc]


def cobertura_glicko(por_liga: dict, ligas: list[str], tamano_grupo: int = 200) -> dict:
    """MD-4: cobertura de los intervalos al 80 % de Glicko. Se ordenan los partidos de la prueba por la puntuación esperada del local y se agrupan de 200 en 200: el grupo
    «cubre» si la puntuación media observada (1 gana, 0,5 empata, 0 pierde) cae dentro del intervalo medio del grupo. Se informa la fracción de grupos que cubren."""
    from backend.api.ml.laplace.extras_experimentales import GlickoIncertidumbre

    casos = []
    for c in ligas:
        g = GlickoIncertidumbre()
        for p in sorted(por_liga[c], key=lambda x: (x["dia"], x["local"])):
            if CORTE_PRUEBA <= p["dia"] < CORTE_RESERVADO:
                pe, lo, hi = g.intervalo_p_local(p)
                casos.append((pe, lo, hi, 1.0 if p["gl"] > p["gv"] else 0.0 if p["gl"] < p["gv"] else 0.5))
            g.despues(p)
    casos.sort(key=lambda x: x[0])
    grupos = [casos[i:i + tamano_grupo] for i in range(0, len(casos) - tamano_grupo + 1, tamano_grupo)]
    cubren = sum(1 for gr in grupos if sum(x[1] for x in gr) / len(gr) <= sum(x[3] for x in gr) / len(gr) <= sum(x[2] for x in gr) / len(gr))
    return {"nominal": 0.8, "n_partidos": len(casos), "grupos": len(grupos), "grupos_que_cubren": cubren, "cobertura": round(cubren / len(grupos), 4) if grupos else None}


def evaluar(nombres: list[str]) -> dict:
    _, art = registro.cargar_vigente_archivo()
    if not art:
        raise SystemExit("no hay modelo vigente")
    hiper = art.get("hiper") or {}
    por_liga = datos.agrupar_por_liga(datos.cargar_partidos_con_vivo()[0])
    ligas = [c for c in art["ligas"] if c in por_liga]
    coef_xg = ajustar_coeficientes_xg(por_liga, ligas) if "xg_propio" in nombres else None
    filas = construir_filas(por_liga, ligas, hiper, nombres)
    desarrollo = [f for f in filas if f["dia"] < CORTE_PRUEBA]
    decide = [f for f in filas if CORTE_PRUEBA <= f["dia"] < CORTE_RESERVADO]
    reservado = [f for f in filas if f["dia"] >= CORTE_RESERVADO]
    muestra = random.Random(SEMILLA).sample(desarrollo, min(MUESTRA_ENTRENAMIENTO, len(desarrollo)))
    pesos_b = ent.ajustar_logistica([f["base"] for f in muestra], [f["y"] for f in muestra], EPOCAS)
    informe = {"semilla": SEMILLA, "hiper_base": hiper, "ligas": len(ligas), "n_desarrollo": len(desarrollo), "n_muestra_entrenamiento": len(muestra), "n_prueba_decide": len(decide),
               "n_reservado": len(reservado), "coeficientes_xg_ajustados_en_desarrollo": coef_xg, "regla": f"mejora >= {MEJORA_MINIMA} de log loss, z <= -{Z_MINIMO} y {SEMESTRES_MINIMOS} de 4 semestres", "variantes": {}}
    for nombre in nombres:
        pesos_v = ent.ajustar_logistica([f["base"] + f["extra"][nombre] for f in muestra], [f["y"] for f in muestra], EPOCAS)
        tasa = tasa_base_por_liga(desarrollo)
        r = comparar_en(decide, nombre, pesos_b, pesos_v, tasa)
        informe["variantes"][nombre] = {"prueba_decide": r, "veredicto": veredicto(r), "reservado_no_decide": comparar_en(reservado, nombre, pesos_b, pesos_v),
                                        "correlacion_con_dif_elo_en_desarrollo": correlacion(desarrollo, nombre)}
        if nombre == "glicko_incertidumbre":
            informe["variantes"][nombre]["cobertura_intervalos_80"] = cobertura_glicko(por_liga, ligas)
        print(nombre, informe["variantes"][nombre]["veredicto"], r.get("dif_log_loss"), r.get("z_log_loss"), flush=True)
    return informe


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--variantes", nargs="*", default=sorted(CALCULADORES))
    ap.add_argument("--salida", type=Path, default=SALIDA)
    args = ap.parse_args()
    informe = evaluar(args.variantes)
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(json.dumps(informe, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"informe: {args.salida}")


if __name__ == "__main__":
    main()
