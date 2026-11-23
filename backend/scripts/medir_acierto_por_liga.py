"""backend/scripts/medir_acierto_por_liga.py — acierto por liga y calibración del modelo, FUERA DE MUESTRA, con intervalos (plan B, UI-6).

Entrena la regresión del modelo vigente (mismas variables) solo con partidos anteriores a 2023-07-01 y mide en lo posterior, sin ver el futuro: por liga, n, acierto con su intervalo de Wilson
y log loss con su intervalo normal; y la calibración global (la probabilidad de la opción más probable frente a lo que ocurrió, en 10 tramos, con intervalo). Es lo que muestran los endpoints
`/api/v1/track-record/por-liga` y `/calibracion` con el origen «histórico, prueba desde 2023-07» (aparte de lo medido en vivo).

Uso:  python backend/scripts/medir_acierto_por_liga.py   (escribe backend/data/resultados/acierto_por_liga_historico.json; datos locales, no se publican)
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.api.ml import datos  # noqa: E402
from backend.api.ml.laplace import entrenamiento as ent, registro  # noqa: E402
from backend.api.services.acierto_por_liga import MIN_CASOS as MIN_PARTIDOS_LIGA, calibracion_de, resumir_liga  # noqa: E402
from evaluar_extras_laplace import CORTE_PRUEBA, EPOCAS, MUESTRA_ENTRENAMIENTO, SEMILLA, construir_filas  # noqa: E402

SALIDA = RAIZ / "backend" / "data" / "resultados" / "acierto_por_liga_historico.json"
ORIGEN = "histórico, prueba desde 2023-07 (modelo reentrenado solo con datos anteriores)"


def medir() -> dict:
    _, art = registro.cargar_vigente_archivo()
    if not art:
        raise SystemExit("no hay modelo vigente")
    hiper = art.get("hiper") or {}
    por_liga = datos.agrupar_por_liga(datos.cargar_partidos_con_vivo()[0])
    ligas = [c for c in art["ligas"] if c in por_liga]
    filas = construir_filas(por_liga, ligas, hiper, [])
    desarrollo = [f for f in filas if f["dia"] < CORTE_PRUEBA]
    muestra = random.Random(SEMILLA).sample(desarrollo, min(MUESTRA_ENTRENAMIENTO, len(desarrollo)))
    pesos = ent.ajustar_logistica([f["base"] for f in muestra], [f["y"] for f in muestra], EPOCAS)
    casos_por_liga: dict[str, list] = {}
    for f in filas:
        if f["dia"] >= CORTE_PRUEBA:
            casos_por_liga.setdefault(f["liga"], []).append((ent.probs_lineal(pesos, f["base"]), f["y"]))
    todos = [c for v in casos_por_liga.values() for c in v]
    return {"origen": ORIGEN, "corte": "2023-07-01", "semilla": SEMILLA, "n_entrenamiento": len(muestra), "n_prueba": len(todos),
            "por_liga": {l: resumir_liga(v) for l, v in sorted(casos_por_liga.items()) if len(v) >= MIN_PARTIDOS_LIGA},
            "global": resumir_liga(todos), "calibracion": calibracion_de(todos)}


if __name__ == "__main__":
    informe = medir()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(informe, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: informe[k] for k in ("origen", "n_prueba", "global", "calibracion")}, indent=1, ensure_ascii=False))
    print(f"ligas con >= {MIN_PARTIDOS_LIGA} partidos de prueba: {len(informe['por_liga'])}; escrito {SALIDA}")
