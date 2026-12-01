"""services/calificacion_goles.py — cómo se califican los goles de un pronóstico del laboratorio.

Se mide con lo que el modelo de verdad predice, que son los goles esperados de cada equipo:
- la probabilidad de «más de 2,5 goles» (log loss) contra la tasa base de lo ocurrido;
- el error medio del total y su sesgo (esperado menos real).
No se mide el marcador exacto: con goles esperados de 1 a 2 por equipo el marcador más probable casi siempre es 1-1 y no distingue a un modelo de otro
(día de prueba 2026-11-23: «1-1» en 10 de 11 partidos). Todo sale de las columnas que ya existen: no hace falta una migración.
"""
from __future__ import annotations

import math
from collections.abc import Iterable

EPS = 1e-12


def prob_mas_de_2_5(goles_local: float | None, goles_visitante: float | None) -> float | None:
    """P(total >= 3) si los goles de cada equipo siguen una Poisson independiente (el total es una Poisson con la suma). None si faltan o no son válidos."""
    if goles_local is None or goles_visitante is None:
        return None
    lam = float(goles_local) + float(goles_visitante)
    if float(goles_local) < 0 or float(goles_visitante) < 0 or lam <= 0:
        return None
    return 1.0 - sum(math.exp(-lam) * lam ** k / math.factorial(k) for k in range(3))


def _log_loss(p: float, ocurrio: int) -> float:
    p = min(max(p, EPS), 1 - EPS)
    return -math.log(p if ocurrio else 1 - p)


def resumen_goles(filas: Iterable) -> dict | None:
    """Resumen de los goles de las filas ya calificadas (con goles esperados y resultado real). None si no hay ninguna."""
    n = aciertos = 0
    err = sesgo = 0.0
    reales: list[int] = []
    probs: list[float] = []
    for f in filas:
        if f.goles_local_real is None or f.goles_visitante_real is None:
            continue
        p = prob_mas_de_2_5(f.goles_local_esperados, f.goles_visitante_esperados)
        if p is None:
            continue
        total_real = f.goles_local_real + f.goles_visitante_real
        ocurrio = int(total_real > 2.5)
        esperado = float(f.goles_local_esperados) + float(f.goles_visitante_esperados)
        n += 1
        reales.append(ocurrio)
        probs.append(p)
        aciertos += int((p > 0.5) == bool(ocurrio))
        err += abs(esperado - total_real)
        sesgo += esperado - total_real
    if not n:
        return None
    ll = sum(_log_loss(p, y) for p, y in zip(probs, reales)) / n
    tasa = sum(reales) / n
    base = sum(_log_loss(tasa, y) for y in reales) / n
    return {
        "n": n,
        "log_loss_mas_2_5": round(ll, 4),
        "log_loss_tasa_base": round(base, 4),
        "tasa_base_mas_2_5": round(tasa, 4),
        "acierto_mas_2_5": aciertos,
        "error_medio_total": round(err / n, 4),
        "sesgo_total": round(sesgo / n, 4),
    }
