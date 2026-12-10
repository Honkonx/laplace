"""Ajuste proporcional iterativo (IPF) de una matriz de marcadores a marginales conocidas.

Dada la matriz P[i][j] de goles (local i, visitante j) de un modelo y las probabilidades 1X2 de otra fuente (p. ej. el mercado sin margen), escala cada bloque
(local gana, empate, visitante gana) para que sume lo que dice la fuente y conserva la forma del reparto dentro de cada bloque. Con una segunda marginal
(más de 2,5 goles) alterna ambos ajustes hasta converger. Es la solución de mínima divergencia KL respecto a la matriz original (el caso discreto del
puente de Schrödinger). Es cálculo puro: no lee la base ni decide nada; solo se usa en el laboratorio en sombra.
"""
from __future__ import annotations

Matriz = list[list[float]]


def _bloque(i: int, j: int) -> int:
    return 0 if i > j else 1 if i == j else 2


def normalizar(m: Matriz) -> Matriz:
    s = sum(sum(f) for f in m)
    if s <= 0:
        raise ValueError("la matriz no suma una cantidad positiva")
    return [[x / s for x in f] for f in m]


def ajustar_a_1x2(m: Matriz, objetivo: tuple[float, float, float]) -> Matriz:
    """Escala los tres bloques de `m` para que sumen `objetivo` (L, E, V). Un bloque con masa 0 y objetivo > 0 no se puede escalar: error."""
    if abs(sum(objetivo) - 1.0) > 1e-6 or min(objetivo) < 0:
        raise ValueError("el objetivo 1X2 debe sumar 1 y no ser negativo")
    m = normalizar(m)
    masa = [0.0, 0.0, 0.0]
    for i, fila in enumerate(m):
        for j, x in enumerate(fila):
            masa[_bloque(i, j)] += x
    if any(masa[b] <= 0 < objetivo[b] for b in range(3)):
        raise ValueError("un bloque sin masa no puede alcanzar su objetivo")
    return [[x * (objetivo[_bloque(i, j)] / masa[_bloque(i, j)] if masa[_bloque(i, j)] > 0 else 0.0) for j, x in enumerate(fila)] for i, fila in enumerate(m)]


def ajustar_a_1x2_y_mas_de(m: Matriz, objetivo: tuple[float, float, float], p_mas: float, linea: int = 2, iteraciones: int = 200, tol: float = 1e-10) -> Matriz:
    """Ajusta a 1X2 y a P(goles totales > `linea`+0,5) = `p_mas` alternando los dos ajustes (IPF)."""
    if not 0 < p_mas < 1:
        raise ValueError("p_mas debe estar entre 0 y 1")
    cur = ajustar_a_1x2(m, objetivo)
    for _ in range(iteraciones):
        arriba = sum(x for i, f in enumerate(cur) for j, x in enumerate(f) if i + j > linea)
        cur = [[x * ((p_mas / arriba) if i + j > linea else ((1 - p_mas) / (1 - arriba))) for j, x in enumerate(f)] for i, f in enumerate(cur)]
        cur = ajustar_a_1x2(cur, objetivo)
        arriba = sum(x for i, f in enumerate(cur) for j, x in enumerate(f) if i + j > linea)
        if abs(arriba - p_mas) < tol:
            break
    return cur


def mas_de(m: Matriz, linea: int = 2) -> float:
    return sum(x for i, f in enumerate(m) for j, x in enumerate(f) if i + j > linea)


def p1x2(m: Matriz) -> tuple[float, float, float]:
    masa = [0.0, 0.0, 0.0]
    for i, f in enumerate(m):
        for j, x in enumerate(f):
            masa[_bloque(i, j)] += x
    return masa[0], masa[1], masa[2]
