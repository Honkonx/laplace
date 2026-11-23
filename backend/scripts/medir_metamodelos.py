"""backend/scripts/medir_metamodelos.py — dos ideas de mezcla de los módulos del consenso, medidas con la puerta común (plan B, MD-9 y MD-11). SOLO medición.

Sobre los registros walk-forward de `evaluar_consenso_historico.py --cache` (cada partido con la probabilidad de cada módulo calculada sin ver el futuro):
- MD-9 Hedge: pesos que se adaptan partido a partido con el mercado como ancla (`ml/hedge_adaptativo.py`), simulados en orden cronológico.
- MD-11 Potenciación de gradiente (HistGradientBoosting de scikit-learn) como metamodelo: entrena en desarrollo (< 2023-07) con las probabilidades de los módulos y predice la prueba.
Se compara, pareado y sobre los mismos partidos, con el consenso vigente y, donde hay cuotas de apertura, con el mercado sin margen. Decide el tramo 2023-07 a 2025-07; el reservado se reporta aparte.

Uso:  python backend/scripts/medir_metamodelos.py --cache .qa/regs_full.pkl   (escribe backend/data/resultados/medicion_metamodelos.json)
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import evaluar_consenso_historico as ech  # noqa: E402
from backend.api.ml.datos import CORTE_RESERVADO  # noqa: E402
from backend.api.ml.hedge_adaptativo import HedgeAdaptativo  # noqa: E402
from backend.api.services import consenso  # noqa: E402

SALIDA = RAIZ / "backend" / "data" / "resultados" / "medicion_metamodelos.json"
CORTE = ech.CORTE
MODULOS = ech.MODULOS_CONSENSO
DIAS_SEMESTRE = 182
MEJORA_MINIMA, Z_MINIMO = 0.001, 3.0


def _mods(r: dict) -> dict[str, tuple[float, float, float]]:
    return {m: tuple(v[:3]) for m, v in ech.escenario_real(r).items() if m in MODULOS}


def simular_hedge(regs: list[dict]) -> dict[int, tuple[float, float, float]]:
    h = HedgeAdaptativo({m: max(w, 0.01) for m, w in consenso.PESOS_BASE.items() if m in MODULOS})
    salida = {}
    for i, r in sorted(enumerate(regs), key=lambda x: x[1]["dia"]):
        mods = _mods(r)
        if not mods:
            continue
        p = h.mezclar(mods)
        if p is not None:
            salida[i] = p
        h.actualizar(mods, ech.metricas.INDICE[r["res"]])
    return salida


def matriz(regs: list[dict]) -> np.ndarray:
    X = np.full((len(regs), len(MODULOS) * 3 + 1), np.nan)
    for i, r in enumerate(regs):
        mods = _mods(r)
        for j, m in enumerate(MODULOS):
            if m in mods:
                X[i, j * 3:j * 3 + 3] = mods[m]
        X[i, -1] = 1.0 if r["A"] is not None else 0.0
    return X


def comparar(regs: list[dict], propia: dict[int, tuple], referencia, nombre_ref: str) -> dict:
    """Pareado sobre los partidos donde existen la propia y la referencia: log loss y RPS de la propia menos la de la referencia."""
    idx = [i for i in propia if referencia(regs[i]) is not None]
    if not idx:
        return {"n": 0}
    y = np.array([ech.metricas.INDICE[regs[i]["res"]] for i in idx])
    mp = ech.metricas_np(np.array([propia[i] for i in idx]), y)
    mr = ech.metricas_np(np.array([referencia(regs[i])[:3] for i in idx]), y)
    d = mp["log_loss"] - mr["log_loss"]
    sem = np.array([(regs[i]["dia"] - CORTE) // DIAS_SEMESTRE for i in idx])
    por_sem = {int(s): round(float(d[sem == s].mean()), 5) for s in sorted(set(sem))}
    return {"referencia": nombre_ref, "n": len(idx), "log_loss_propia": round(float(mp["log_loss"].mean()), 5), "log_loss_referencia": round(float(mr["log_loss"].mean()), 5),
            "dif_log_loss": round(float(d.mean()), 5), "z_log_loss": ech._z(d), "dif_rps": round(float((mp["rps"] - mr["rps"]).mean()), 5),
            "dif_por_semestre": por_sem, "semestres_que_mejoran": f"{sum(1 for v in por_sem.values() if v < 0)}/{len(por_sem)}"}


def veredicto(r: dict) -> str:
    sem = r.get("dif_por_semestre", {})
    ok = r.get("n") and r["dif_log_loss"] <= -MEJORA_MINIMA and (r["z_log_loss"] or 0) <= -Z_MINIMO and sum(1 for v in sem.values() if v < 0) >= min(3, len(sem))
    return "aceptada en sombra" if ok else "rechazada"


def medir(regs: list[dict]) -> dict:
    def vigente(r):
        c = ech.consenso_de(r, "real", None)
        return c["probs"] if c else None

    mercado = lambda r: r["m_ap_shin"]  # noqa: E731
    decide = [i for i, r in enumerate(regs) if CORTE <= r["dia"] < CORTE_RESERVADO]
    reservado = [i for i, r in enumerate(regs) if r["dia"] >= CORTE_RESERVADO]
    informe = {"n_registros": len(regs), "n_prueba_decide": len(decide), "n_reservado": len(reservado), "regla": f"mejora >= {MEJORA_MINIMA} de log loss, z <= -{Z_MINIMO} y 3 semestres"}

    hedge = simular_hedge(regs)
    # HGB: entrena solo con desarrollo y escenario real
    from sklearn.ensemble import HistGradientBoostingClassifier

    X = matriz(regs)
    y = np.array([ech.metricas.INDICE[r["res"]] for r in regs])
    dev = np.array([i for i, r in enumerate(regs) if r["dia"] < CORTE and _mods(r)])
    modelo = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, max_depth=4, l2_regularization=1.0, random_state=11)
    modelo.fit(X[dev], y[dev])
    destino = np.array([i for i in decide + reservado if _mods(regs[i])])
    prob = modelo.predict_proba(X[destino])
    hgb = {int(i): tuple(map(float, p)) for i, p in zip(destino, prob)}

    for nombre, propia in (("hedge_mercado_ancla", hedge), ("boosting_metamodelo", hgb)):
        informe[nombre] = {}
        for etiqueta, conjunto in (("prueba_decide", decide), ("reservado_no_decide", reservado)):
            p = {i: propia[i] for i in conjunto if i in propia}
            informe[nombre][etiqueta] = {"contra_consenso_vigente": comparar(regs, p, vigente, "consenso vigente"), "contra_mercado_apertura": comparar(regs, p, mercado, "mercado de apertura sin margen")}
        informe[nombre]["veredicto_contra_consenso_vigente"] = veredicto(informe[nombre]["prueba_decide"]["contra_consenso_vigente"])
        informe[nombre]["veredicto_contra_mercado"] = veredicto(informe[nombre]["prueba_decide"]["contra_mercado_apertura"])
    return informe


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--salida", type=Path, default=SALIDA)
    args = ap.parse_args()
    regs, _hp = pickle.loads(args.cache.read_bytes())    # lo genera `evaluar_consenso_historico.py --cache` en .qa/ (local)
    informe = medir(regs)
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(json.dumps(informe, indent=1, ensure_ascii=False), encoding="utf-8")
    for n in ("hedge_mercado_ancla", "boosting_metamodelo"):
        print(n, informe[n]["veredicto_contra_consenso_vigente"], informe[n]["veredicto_contra_mercado"])
    print(f"informe: {args.salida}")


if __name__ == "__main__":
    main()
