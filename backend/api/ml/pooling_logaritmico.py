"""Mezcla logarítmica de módulos frente a la lineal (plan B, MD-8). Solo para MEDIR: no es el consenso de producción.

Lineal:       P = sum_k w_k * p_k / sum_k w_k            (lo que hace `services/consenso.py`)
Logarítmica:  P ∝ prod_k p_k ** w_k                      (media geométrica ponderada, renormalizada)

La logarítmica puede «extremizar» (con pesos que suman más de 1 sus probabilidades son más afiladas que las de cualquiera de sus partes), por eso los
pesos no se obligan a sumar 1. Los módulos ausentes de un partido no aportan (máscara).
"""
from __future__ import annotations

import numpy as np

EPS = 1e-9


def mezcla_logaritmica(X: np.ndarray, M: np.ndarray, w: np.ndarray) -> np.ndarray:
    """X: (n, módulos, 3) probabilidades; M: (n, módulos) disponibilidad; w: (módulos,) pesos >= 0. Devuelve (n, 3) con filas que suman 1."""
    logs = np.log(np.maximum(X, EPS))
    L = (logs * (M * w)[:, :, None]).sum(1)
    L = L - L.max(1, keepdims=True)
    P = np.exp(L)
    return P / P.sum(1, keepdims=True)


def mezcla_lineal(X: np.ndarray, M: np.ndarray, w: np.ndarray) -> np.ndarray:
    pesos = M * w
    total = pesos.sum(1, keepdims=True)
    return (X * pesos[:, :, None]).sum(1) / np.where(total > 0, total, 1.0)


def _log_loss(P: np.ndarray, y: np.ndarray) -> float:
    return float(-np.log(np.maximum(P[np.arange(len(y)), y], EPS)).mean())


def aprender_pesos_log(X: np.ndarray, M: np.ndarray, y: np.ndarray, semilla: int = 0) -> dict:
    """Pesos (>= 0, sin suma fija) que minimizan el log-loss de la mezcla logarítmica en los datos que se le pasan (desarrollo)."""
    from scipy.optimize import minimize

    validos = M.any(1)
    X, M, y = X[validos], M[validos], y[validos]
    k = M.shape[1]

    def perdida(theta: np.ndarray) -> float:
        return _log_loss(mezcla_logaritmica(X, M, np.exp(theta)), y)

    rng = np.random.default_rng(semilla)
    mejor = None
    for inicio in [np.full(k, np.log(1.0 / k))] + [rng.normal(-1.0, 0.7, size=k) for _ in range(4)]:
        res = minimize(perdida, inicio, method="L-BFGS-B")
        if mejor is None or res.fun < mejor.fun:
            mejor = res
    w = np.exp(mejor.x)
    return {"pesos": w, "suma_pesos": float(w.sum()), "log_loss_dev": float(mejor.fun), "n_dev": int(len(y))}
