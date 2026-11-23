"""goles_tiros.py — variante EN SOMBRA `laplace_goles_tiros`: λ de goles mezclada con la de tiros y tiros a puerta (plan B, GO-4). Nunca entra al consenso.

La mezcla es geométrica y sus pesos salieron de `backend/scripts/medir_goles_con_tiros.py` (puerta común, 45.895 partidos de desarrollo y 21.765 de prueba): peso de tiros 0,5, peso de tiros
a puerta 0,2 y exponente de encogimiento 1,0. Mejora la verosimilitud de Poisson por equipo-partido en +0,0095 (z 15,6). **Depende de la licencia de los datos de tiros** (football-data.co.uk limita su
uso a particulares y no a entrenar productos con bots o IA); por eso solo se registra en sombra y su promoción queda a decisión de quien mantiene el proyecto.
"""
from __future__ import annotations

import math

from backend.api.ml.laplace import goles

PESO_TIROS, PESO_PUERTA, EXPONENTE = 0.5, 0.2, 1.0
VARIANTE = "laplace_goles_tiros"


def lambda_mezclada(base: float, tiros: float, puerta: float, media: float, peso_tiros: float = PESO_TIROS, peso_puerta: float = PESO_PUERTA, exponente: float = EXPONENTE) -> float:
    """Misma fórmula que `medir_goles_con_tiros._lam`: mezcla geométrica de las tres λ y encogimiento hacia la media de la liga."""
    mezcla = (1 - peso_tiros - peso_puerta) * math.log(base) + peso_tiros * math.log(max(tiros, 1e-3)) + peso_puerta * math.log(max(puerta, 1e-3))
    return goles.encoger(math.exp(mezcla), media, exponente)


def lambdas_de_estado(estado, local: str, visitante: str) -> tuple[float, float] | None:
    """(λ local, λ visitante) de la variante con el estado de la liga, o None si el estado no tiene tiros suficientes de ambos equipos (se hace lo mismo que en la medición)."""
    if estado.n_tiros < 50 or local not in estado.t_for or visitante not in estado.t_for or estado.media_t <= 0 or estado.media_a <= 0:
        return None
    lh, la = estado.lambdas(local, visitante)
    mt, ma = estado.media_t, estado.media_a

    def f(d: dict, k: str) -> float:
        return max(d.get(k, 0.0), 0.5)

    th = estado.media_local * (f(estado.t_for, local) / mt) * (f(estado.t_con, visitante) / mt)
    ta = estado.media_visita * (f(estado.t_for, visitante) / mt) * (f(estado.t_con, local) / mt)
    ah = estado.media_local * (f(estado.a_for, local) / ma) * (f(estado.a_con, visitante) / ma)
    aa = estado.media_visita * (f(estado.a_for, visitante) / ma) * (f(estado.a_con, local) / ma)
    return lambda_mezclada(lh, th, ah, estado.media_local), lambda_mezclada(la, ta, aa, estado.media_visita)
