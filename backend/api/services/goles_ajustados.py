"""Mercados de goles de un partido ajustados al 1X2 del mercado (informativo).

Reconstruye la matriz de marcadores con Poisson independiente desde las λ del motor y la ajusta a las cuotas 1X2 sin margen (`ml/ajuste_marginales`).
Medido (2026-12-10, 124.970 partidos con cuotas): mejora el Brier de más de 2,5 (−0,00094) y el log loss del marcador (−0,0282) frente a la matriz sola.
No cambia el pick, el 1X2 ni el consenso: es un dato extra, rotulado estimación. Sin cuotas válidas o λ, devuelve None.
"""
from __future__ import annotations

import math

from backend.api.ml import ajuste_marginales as aj

MAX_GOLES = 10


def _pmf(lam: float) -> list[float]:
    p = [math.exp(-lam)]
    for k in range(1, MAX_GOLES + 1):
        p.append(p[-1] * lam / k)
    return p


def calcular(lambda_local: float | None, lambda_visit: float | None, odds: tuple[float | None, float | None, float | None]) -> dict | None:
    """{"prob_mas_2_5", "prob_menos_2_5", "prob_ambos_anotan", "marcador_probable", "prob_marcador"} o None si no hay datos suficientes."""
    if not lambda_local or not lambda_visit or lambda_local <= 0 or lambda_visit <= 0:
        return None
    if any(o is None or o <= 1 for o in odds):
        return None
    inv = [1 / o for o in odds]                    # type: ignore[operator]
    total = sum(inv)
    objetivo = tuple(x / total for x in inv)
    a, b = _pmf(lambda_local), _pmf(lambda_visit)
    try:
        m = aj.ajustar_a_1x2(aj.normalizar([[x * y for y in b] for x in a]), objetivo)    # type: ignore[arg-type]
    except ValueError:
        return None
    mas = aj.mas_de(m)
    ambos = sum(x for i, f in enumerate(m) for j, x in enumerate(f) if i > 0 and j > 0)
    i, j = max(((i, j) for i in range(len(m)) for j in range(len(m))), key=lambda ij: m[ij[0]][ij[1]])
    return {"prob_mas_2_5": round(mas, 4), "prob_menos_2_5": round(1 - mas, 4), "prob_ambos_anotan": round(ambos, 4),
            "marcador_probable": f"{i}-{j}", "prob_marcador": round(m[i][j], 4), "estimacion": True,
            "nota": "Estimación del modelo ajustada a las cuotas del mercado; no es una certeza."}
