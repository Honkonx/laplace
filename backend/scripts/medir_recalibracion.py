"""medir_recalibracion.py — ¿corregir la confianza del modelo mejora algo fuera de muestra? (plan 15, `CP-3`). Solo MIDE: no cambia el modelo, los pesos ni el consenso.

  python backend/scripts/medir_recalibracion.py [--ligas E0 SP1 D1 I1 F1 N1 P1]

Tres tramos (`ml/datos.py`, `CORTE_RESERVADO`): **desarrollo** (2021-07-01 a 2023-06-30: aquí se AJUSTA la corrección), **prueba** (2023-07-01 a 2025-06-30: aquí se decide si ayuda) y
**reservado** (desde 2025-07-01: solo se reporta, no decide nada). Cada tramo se repite a ciegas con la máquina del tiempo (`ml/laplace/repeticion.py`): el modelo solo ve lo anterior.

Correcciones medidas (sobre las probabilidades 1X2 ya pronosticadas):
- **temperatura:** p_i ∝ p_i^(1/T), un solo parámetro T;
- **banda ALTA:** la probabilidad del pick pasa por una logística ajustada (Platt) y el resto se reparte en proporción; solo se aplica a los picks con probabilidad ≥ 0,60.

Para cada una: log loss, RPS, Brier y ECE antes y después, la diferencia pareada con IC95 por bootstrap en bloques de semana y la calibración de la banda ALTA (acierto contra probabilidad dicha).
Promoverla sería otra decisión (`evidencia-historica-antes-de-promover.md`): aquí solo se dice si habría pasado la puerta (mejora ≥ 0,001 de log loss con IC95 sobre cero en la prueba **y** en el reservado)."""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from backend.api.ml import comparacion, datos, metricas  # noqa: E402
from backend.api.ml.laplace import entrenamiento as ent, repeticion as rep  # noqa: E402

QA = RAIZ / ".qa" / "recalibracion"
TRAMOS = {"desarrollo": (date(2021, 7, 1), date(2023, 6, 30)), "prueba": (date(2023, 7, 1), date(2025, 6, 30)), "reservado": (date(2025, 7, 1), None)}
UMBRAL_ALTA = 0.60
R = ("H", "D", "A")


def _base():
    QA.mkdir(parents=True, exist_ok=True)
    return rep.crear_base_temporal(Path(tempfile.mkdtemp(prefix="rc_", dir=QA)) / "repeticion.db")


def casos_del_tramo(por_liga: dict, ligas: list[str], desde: date, hasta: date) -> list[dict]:
    """Un solo entrenamiento anterior al tramo y la repetición a ciegas; devuelve los casos (probabilidades y resultado)."""
    t = time.time()
    art = rep.entrenar_sin_fuga(por_liga, desde, ligas)
    res = rep.repetir(por_liga, ligas, desde, hasta, _base(), paso_min=120, artefacto=art, n_boot=50)
    print(f"  tramo {desde}..{hasta}: {res['verificados']} verificados, cero fugas {res['fugas']['cero_fugas']} ({time.time() - t:.0f} s)", flush=True)
    return res["casos"]


# ───────────────────────────────────────────── las correcciones
def temperatura(p: tuple, T: float) -> tuple:
    v = [max(x, 1e-12) ** (1.0 / T) for x in p]
    s = sum(v)
    return tuple(x / s for x in v)


def _logit(x: float) -> float:
    x = min(max(x, 1e-6), 1 - 1e-6)
    return math.log(x / (1 - x))


def alta(p: tuple, a: float, b: float) -> tuple:
    """Solo si el pick supera UMBRAL_ALTA: su probabilidad pasa por sigmoide(a + b·logit(p)); el resto se reparte en proporción."""
    i = max(range(3), key=lambda k: p[k])
    if p[i] < UMBRAL_ALTA:
        return tuple(p)
    nuevo = 1 / (1 + math.exp(-(a + b * _logit(p[i]))))
    resto = 1 - p[i]
    out = [x * (1 - nuevo) / resto if resto > 0 else (1 - nuevo) / 2 for x in p]
    out[i] = nuevo
    return tuple(out)


def ajustar_temperatura(casos: list[dict]) -> float:
    mejor = (1e9, 1.0)
    for k in range(70, 161):
        T = k / 100
        ll = sum(metricas.log_loss(temperatura(c["p"], T), c["resultado"]) for c in casos) / len(casos)
        mejor = min(mejor, (ll, T))
    return mejor[1]


def ajustar_alta(casos: list[dict]) -> tuple[float, float]:
    """Regresión logística de «acertó el pick» sobre logit(p del pick) con los picks ALTA del desarrollo (descenso por gradiente, 2 parámetros)."""
    datos_ = [(_logit(max(c["p"])), 1.0 if R[max(range(3), key=lambda k: c["p"][k])] == c["resultado"] else 0.0) for c in casos if max(c["p"]) >= UMBRAL_ALTA]
    a, b = 0.0, 1.0
    for _ in range(4000):
        ga = gb = 0.0
        for x, y in datos_:
            e = 1 / (1 + math.exp(-(a + b * x))) - y
            ga += e
            gb += e * x
        a -= 0.5 * ga / len(datos_)
        b -= 0.5 * gb / len(datos_)
    return a, b


# ───────────────────────────────────────────── las medidas
def medidas(casos: list[dict], f) -> dict:
    preds = [(f(c["p"]), c["resultado"]) for c in casos]
    return {"log_loss": sum(metricas.log_loss(p, r) for p, r in preds) / len(preds), "rps": sum(metricas.rps(p, r) for p, r in preds) / len(preds),
            "brier": sum(metricas.brier(p, r) for p, r in preds) / len(preds), "ece": ent.ece(preds)}


def banda_alta(casos: list[dict], f) -> dict:
    sel = [(f(c["p"]), c["resultado"]) for c in casos if max(c["p"]) >= UMBRAL_ALTA]   # la banda se define por la probabilidad ORIGINAL
    if not sel:
        return {"n": 0}
    aciertos = sum(1 for p, r in sel if R[max(range(3), key=lambda k: p[k])] == r)
    lo, hi = rep.wilson(aciertos, len(sel))
    dicha = sum(max(p) for p, _ in sel) / len(sel)
    return {"n": len(sel), "acierto": aciertos / len(sel), "ic95": [lo, hi], "prob_dicha": dicha, "calibrada": lo <= dicha <= hi}


def mejora(casos: list[dict], f, n_boot: int = 500) -> dict:
    """Diferencia pareada de log loss (original − corregida): positiva = la corrección ayuda."""
    bloques = [c["dia"] // 7 for c in casos]
    orig = [metricas.log_loss(c["p"], c["resultado"]) for c in casos]
    nuevo = [metricas.log_loss(f(c["p"]), c["resultado"]) for c in casos]
    r = comparacion.comparar_perdidas(orig, nuevo, bloques, n_boot)
    return {"mejora_log_loss": r["diferencia_media"], "ic95": r["ic95"], "z": r["z"]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ligas", nargs="+", default=["E0", "SP1", "D1", "I1", "F1", "N1", "P1"])
    a = ap.parse_args()
    por_liga = datos.agrupar_por_liga(datos.cargar_partidos_con_vivo()[0])
    ultimo = max(p["dia"] for liga in a.ligas for p in por_liga[liga])
    print("repitiendo los tramos a ciegas...", flush=True)
    casos = {}
    for nombre, (d, h) in TRAMOS.items():
        casos[nombre] = casos_del_tramo(por_liga, a.ligas, d, h or date.fromordinal(ultimo))
    T = ajustar_temperatura(casos["desarrollo"])
    ca, cb = ajustar_alta(casos["desarrollo"])
    correcciones = {"original": lambda p: tuple(p), f"temperatura T={T:.2f}": lambda p: temperatura(p, T), f"banda ALTA (a={ca:.3f}, b={cb:.3f})": lambda p: alta(p, ca, cb)}
    salida = {"parametros": {"T": T, "alta_a": ca, "alta_b": cb}, "n": {k: len(v) for k, v in casos.items()}, "tramos": {}}
    for tramo in ("desarrollo", "prueba", "reservado"):
        salida["tramos"][tramo] = {}
        for nombre, f in correcciones.items():
            fila = {"medidas": medidas(casos[tramo], f), "banda_alta": banda_alta(casos[tramo], f)}
            if nombre != "original":
                fila["frente_al_original"] = mejora(casos[tramo], f)
            salida["tramos"][tramo][nombre] = fila
    for nombre in list(correcciones)[1:]:
        p, r_ = salida["tramos"]["prueba"][nombre]["frente_al_original"], salida["tramos"]["reservado"][nombre]["frente_al_original"]
        pasa = all(x["mejora_log_loss"] >= 0.001 and x["ic95"][0] > 0 for x in (p, r_))
        salida.setdefault("habria_pasado_la_puerta", {})[nombre] = pasa
    QA.mkdir(parents=True, exist_ok=True)
    destino = QA / "recalibracion.json"
    destino.write_text(json.dumps(salida, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"n por tramo: {salida['n']}")
    for tramo, filas in salida["tramos"].items():
        print(f"== {tramo}")
        for nombre, fila in filas.items():
            m, b = fila["medidas"], fila["banda_alta"]
            extra = fila.get("frente_al_original")
            print(f"  {nombre:38s} logloss {m['log_loss']:.5f} rps {m['rps']:.5f} brier {m['brier']:.5f} ece {m['ece']:.4f} | ALTA n={b['n']} acierto {b.get('acierto', 0):.3f} IC95 [{b.get('ic95', [0, 0])[0]:.3f},{b.get('ic95', [0, 0])[1]:.3f}] dicha {b.get('prob_dicha', 0):.3f} calibrada={b.get('calibrada')}"
                  + (f" | mejora log loss {extra['mejora_log_loss']:+.5f} IC95 [{extra['ic95'][0]:+.5f},{extra['ic95'][1]:+.5f}]" if extra else ""))
    print("habria pasado la puerta (mejora >= 0,001 con IC95 sobre cero en prueba y en reservado):", salida["habria_pasado_la_puerta"])
    print(f"escrito en {destino.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
