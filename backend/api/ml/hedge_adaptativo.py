"""hedge_adaptativo.py — pesos adaptativos de los módulos del consenso con el algoritmo Hedge y el mercado como ancla (plan B, MD-9). Solo para MEDIR y para correr en sombra.

Cada módulo arranca con su peso de partida (el mercado pesa más) y, tras cada partido ya resuelto, su peso se multiplica por `exp(-eta * pérdida)` (pérdida = log loss del módulo en ese partido, acotada).
El peso efectivo mezcla lo aprendido con el de partida: `(1 - ancla) * hedge + ancla * partida`, de modo que el mercado nunca deja de pesar. La mezcla es lineal y se renormaliza entre los
módulos presentes. No toca `consenso.py`: promover algo al consenso es una decisión de quien mantiene el proyecto, con evidencia (`evidencia-historica-antes-de-promover.md`).
"""
from __future__ import annotations

import math

ETA_DEFECTO, ANCLA_DEFECTO, PERDIDA_MAXIMA = 0.05, 0.30, 3.0


class HedgeAdaptativo:
    def __init__(self, pesos_partida: dict[str, float], eta: float = ETA_DEFECTO, ancla: float = ANCLA_DEFECTO) -> None:
        total = sum(pesos_partida.values())
        self.partida = {m: w / total for m, w in pesos_partida.items()}
        self.log_pesos = {m: 0.0 for m in pesos_partida}
        self.eta, self.ancla = eta, ancla

    def pesos(self, presentes: list[str]) -> dict[str, float]:
        """Pesos normalizados entre los módulos presentes."""
        logs = {m: math.log(self.partida[m]) + self.log_pesos[m] for m in presentes if m in self.partida}
        if not logs:
            return {}
        tope = max(logs.values())                                  # relativo a los PRESENTES: si dominó un módulo ausente, los demás no se subdesbordan a 0
        base = {m: math.exp(v - tope) for m, v in logs.items()}
        total = sum(base.values())
        if not total:
            return {}
        parte_hedge = {m: v / total for m, v in base.items()}
        suma_partida = sum(self.partida[m] for m in parte_hedge)
        mezclado = {m: (1 - self.ancla) * parte_hedge[m] + self.ancla * self.partida[m] / suma_partida for m in parte_hedge}
        s = sum(mezclado.values())
        return {m: v / s for m, v in mezclado.items()}

    def mezclar(self, probs: dict[str, tuple[float, float, float]]) -> tuple[float, float, float] | None:
        w = self.pesos(list(probs))
        if not w:
            return None
        return tuple(sum(w[m] * probs[m][i] for m in w) for i in range(3))  # type: ignore[return-value]

    def actualizar(self, probs: dict[str, tuple[float, float, float]], indice_resultado: int) -> None:
        """Tras conocer el resultado: cada módulo presente baja su peso según su log loss en ese partido."""
        for m, p in probs.items():
            if m in self.log_pesos:
                perdida = min(-math.log(max(p[indice_resultado], 1e-9)), PERDIDA_MAXIMA)
                self.log_pesos[m] -= self.eta * perdida
        centro = max(self.log_pesos.values())
        for m in self.log_pesos:                                  # evita desbordes numéricos sin cambiar los pesos relativos
            self.log_pesos[m] -= centro
