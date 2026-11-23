"""extras_experimentales.py — calculadores de variables EXTRA del modelo Laplace para medirlas antes de que entren (plan B: MP-7, MP-8, MD-10).

Cada calculador se usa por liga, partido a partido y en orden de fecha: `antes(p)` devuelve las variables con lo ocurrido ANTES del partido y `despues(p)` incorpora el resultado.
Nada mira el futuro. No forman parte del modelo de producción: los usa `backend/scripts/evaluar_extras_laplace.py` con la puerta común y, si una variable gana, entra al
modelo solo por una decisión aparte (`evidencia-historica-antes-de-promover.md`).
"""
from __future__ import annotations

import math

TOPE_DESCANSO, VENTANA_CONGESTION, TOPE_CONGESTION = 14, 14, 4
K_CONTRACCION = 15           # pseudo-partidos con los que la localía de un equipo se encoge hacia la de su liga (fijado antes de medir: sin ajuste en prueba)
LAMBDA_PI, GAMMA_PI, C_PI = 0.06, 0.5, 3.0   # valores del artículo de Constantinou y Fenton (2013)


class DescansoCongestion:
    """MP-7: diferencia de descanso (días desde el último partido, tope 14) y de congestión (partidos en los 14 días previos, tope 4) entre local y visitante. Solo usa fechas de la propia liga."""
    nombre, n_variables = "descanso_congestion", 2

    def __init__(self) -> None:
        self.dias: dict[str, list[int]] = {}

    def _de(self, equipo: str, dia: int) -> tuple[float, float]:
        previos = [d for d in self.dias.get(equipo, []) if d < dia]      # solo partidos anteriores a la fecha: aunque llegue uno posterior, no cuenta
        descanso = min(dia - previos[-1], TOPE_DESCANSO) if previos else TOPE_DESCANSO
        congestion = min(sum(1 for d in previos if dia - VENTANA_CONGESTION <= d < dia), TOPE_CONGESTION)
        return float(descanso), float(congestion)

    def antes(self, p: dict) -> list[float]:
        dl, cl = self._de(p["local"], p["dia"])
        dv, cv = self._de(p["visitante"], p["dia"])
        return [(dl - dv) / TOPE_DESCANSO, (cl - cv) / TOPE_CONGESTION]

    def despues(self, p: dict) -> None:
        for equipo in (p["local"], p["visitante"]):
            self.dias.setdefault(equipo, []).append(p["dia"])


class LocaliaContraida:
    """MP-8: ventaja de local por equipo, encogida hacia la de la liga con `n / (n + K)`. Variables: la desviación del local EN CASA y la del visitante FUERA respecto de la media de la liga."""
    nombre, n_variables = "localia_contraida", 2

    def __init__(self, k: float = K_CONTRACCION) -> None:
        self.k, self.suma_casa, self.n_casa, self.suma_fuera, self.n_fuera = k, {}, {}, {}, {}
        self.total_dif, self.total_n = 0.0, 0

    def _media_liga(self) -> float:
        return self.total_dif / self.total_n if self.total_n else 0.0

    def _encogida(self, suma: dict, n: dict, equipo: str) -> float:
        return suma.get(equipo, 0.0) / (n.get(equipo, 0) + self.k)

    def antes(self, p: dict) -> list[float]:
        return [self._encogida(self.suma_casa, self.n_casa, p["local"]), self._encogida(self.suma_fuera, self.n_fuera, p["visitante"])]

    def despues(self, p: dict) -> None:
        dif, mu = p["gl"] - p["gv"], self._media_liga()
        self.suma_casa[p["local"]] = self.suma_casa.get(p["local"], 0.0) + (dif - mu)
        self.n_casa[p["local"]] = self.n_casa.get(p["local"], 0) + 1
        self.suma_fuera[p["visitante"]] = self.suma_fuera.get(p["visitante"], 0.0) + (mu - dif)
        self.n_fuera[p["visitante"]] = self.n_fuera.get(p["visitante"], 0) + 1
        self.total_dif += dif
        self.total_n += 1


class PiRatings:
    """MD-10: pi-ratings (Constantinou y Fenton, 2013): una valoración de local y otra de visitante por equipo, actualizadas con el error de la diferencia de goles esperada. Variable: la diferencia de goles esperada."""
    nombre, n_variables = "pi_ratings", 1

    def __init__(self, lam: float = LAMBDA_PI, gamma: float = GAMMA_PI) -> None:
        self.lam, self.gamma, self.casa, self.fuera = lam, gamma, {}, {}

    @staticmethod
    def _goles_esperados(r: float) -> float:
        return (1 if r >= 0 else -1) * (10 ** (abs(r) / C_PI) - 1)

    def esperada(self, local: str, visitante: str) -> float:
        return self._goles_esperados(self.casa.get(local, 0.0)) - self._goles_esperados(self.fuera.get(visitante, 0.0))

    def antes(self, p: dict) -> list[float]:
        return [self.esperada(p["local"], p["visitante"])]

    def despues(self, p: dict) -> None:
        esperada, observada = self.esperada(p["local"], p["visitante"]), float(p["gl"] - p["gv"])
        error = observada - esperada
        psi = C_PI * math.copysign(math.log10(1 + abs(error)), error)
        delta_casa, delta_fuera = psi * self.lam, -psi * self.lam
        local, visita = p["local"], p["visitante"]
        self.casa[local] = self.casa.get(local, 0.0) + delta_casa
        self.fuera[local] = self.fuera.get(local, 0.0) + delta_casa * self.gamma                 # lo que mejora en casa se contagia a su valoración de visitante
        self.fuera[visita] = self.fuera.get(visita, 0.0) + delta_fuera
        self.casa[visita] = self.casa.get(visita, 0.0) + delta_fuera * self.gamma


COEF_XG = {"fuera": 0.03, "puerta": 0.30}     # goles esperados por tiro (fuera de puerta y a puerta); `evaluar_extras_laplace.py` los ajusta SOLO con desarrollo antes de construir las filas
ALFA_XG = 0.08


class XgPropio:
    """MJ-4: xG propio desde tiros: cada equipo acumula (memoria exponencial) los xG a favor y en contra de sus partidos con tiros; variable = diferencia de xG neto local menos visitante. Sin tiros, 0."""
    nombre, n_variables = "xg_propio", 1

    def __init__(self) -> None:
        self.a_favor, self.en_contra = {}, {}

    @staticmethod
    def _xg(tiros: float, puerta: float) -> float:
        return COEF_XG["fuera"] * max(tiros - puerta, 0.0) + COEF_XG["puerta"] * puerta

    def antes(self, p: dict) -> list[float]:
        neto = lambda e: self.a_favor.get(e, 0.0) - self.en_contra.get(e, 0.0)  # noqa: E731
        if p["local"] not in self.a_favor or p["visitante"] not in self.a_favor:
            return [0.0]
        return [neto(p["local"]) - neto(p["visitante"])]

    def despues(self, p: dict) -> None:
        tl, tv, al, av = p.get("tl"), p.get("tv"), p.get("al"), p.get("av")
        if None in (tl, tv, al, av):
            return
        xg_l, xg_v = self._xg(tl, al), self._xg(tv, av)
        for equipo, a_fav, en_con in ((p["local"], xg_l, xg_v), (p["visitante"], xg_v, xg_l)):
            self.a_favor[equipo] = (1 - ALFA_XG) * self.a_favor.get(equipo, a_fav) + ALFA_XG * a_fav
            self.en_contra[equipo] = (1 - ALFA_XG) * self.en_contra.get(equipo, en_con) + ALFA_XG * en_con


RD_INICIAL, RD_MAXIMO, C_GLICKO, VENTAJA_GLICKO = 200.0, 350.0, 12.0, 65.0
Q_GLICKO = math.log(10) / 400


class GlickoIncertidumbre:
    """MD-4: valoración tipo Glicko-1 (media y desviación por equipo; la desviación crece con los días sin jugar y baja al jugar). Variables: diferencia de valoración atenuada por la incertidumbre y la incertidumbre combinada."""
    nombre, n_variables = "glicko_incertidumbre", 2

    def __init__(self) -> None:
        self.r, self.rd, self.ultimo = {}, {}, {}

    @staticmethod
    def _g(rd: float) -> float:
        return 1.0 / math.sqrt(1.0 + 3.0 * Q_GLICKO ** 2 * rd ** 2 / math.pi ** 2)

    def _rd_ahora(self, e: str, dia: int) -> float:
        rd = self.rd.get(e, RD_INICIAL)
        return min(math.sqrt(rd ** 2 + C_GLICKO ** 2 * max(dia - self.ultimo.get(e, dia), 0) / 30.0), RD_MAXIMO)

    def intervalo_p_local(self, p: dict, z: float = 1.2816) -> tuple[float, float, float]:
        """(p, bajo, alto): puntuación esperada del local y su intervalo al 80 % por la incertidumbre de los dos equipos."""
        rl, rv = self.r.get(p["local"], 1500.0), self.r.get(p["visitante"], 1500.0)
        rd_c = math.sqrt(self._rd_ahora(p["local"], p["dia"]) ** 2 + self._rd_ahora(p["visitante"], p["dia"]) ** 2)
        d = rl + VENTAJA_GLICKO - rv
        f = lambda x: 1.0 / (1.0 + 10 ** (-x / 400.0))  # noqa: E731
        return f(d * self._g(rd_c)), f((d - z * rd_c) * self._g(rd_c)), f((d + z * rd_c) * self._g(rd_c))

    def antes(self, p: dict) -> list[float]:
        rl, rv = self.r.get(p["local"], 1500.0), self.r.get(p["visitante"], 1500.0)
        rd_c = math.sqrt(self._rd_ahora(p["local"], p["dia"]) ** 2 + self._rd_ahora(p["visitante"], p["dia"]) ** 2)
        return [(rl + VENTAJA_GLICKO - rv) * self._g(rd_c) / 400.0, rd_c / 400.0]

    def despues(self, p: dict) -> None:
        marcador = 1.0 if p["gl"] > p["gv"] else 0.0 if p["gl"] < p["gv"] else 0.5
        previos = {e: (self.r.get(e, 1500.0), self._rd_ahora(e, p["dia"])) for e in (p["local"], p["visitante"])}
        for propio, rival, s, signo in ((p["local"], p["visitante"], marcador, 1.0), (p["visitante"], p["local"], 1.0 - marcador, -1.0)):
            r, rd = previos[propio]
            rr, rrd = previos[rival]
            g = self._g(rrd)
            e = 1.0 / (1.0 + 10 ** (-g * (r + signo * VENTAJA_GLICKO - rr) / 400.0))
            d2 = 1.0 / (Q_GLICKO ** 2 * g ** 2 * e * (1 - e))
            nuevo_rd = math.sqrt(1.0 / (1.0 / rd ** 2 + 1.0 / d2))
            self.r[propio] = r + Q_GLICKO / (1.0 / rd ** 2 + 1.0 / d2) * g * (s - e)
            self.rd[propio] = nuevo_rd
            self.ultimo[propio] = p["dia"]


Q_KALMAN, P_INICIAL, VARIANZA_GOLES = 0.003, 0.25, 1.3


class KalmanAtaqueDefensa:
    """MD-5: estado-espacio de ataque y defensa por equipo (paseo aleatorio con ruido Q, observaciones gaussianas de goles, covarianza diagonal). Variable: diferencia de goles esperados local menos visitante."""
    nombre, n_variables = "kalman_ataque_defensa", 1

    def __init__(self) -> None:
        self.a, self.d, self.pa, self.pd = {}, {}, {}, {}
        self.n, self.total_l, self.total_v = 0, 0.0, 0.0

    def _medias(self) -> tuple[float, float]:
        return (self.total_l / self.n, self.total_v / self.n) if self.n else (1.4, 1.1)

    def _mu(self, atacante: str, defensor: str, media: float) -> float:
        return media + self.a.get(atacante, 0.0) - self.d.get(defensor, 0.0)

    def antes(self, p: dict) -> list[float]:
        ml, mv = self._medias()
        return [self._mu(p["local"], p["visitante"], ml) - self._mu(p["visitante"], p["local"], mv)]

    def _observar(self, atacante: str, defensor: str, media: float, goles: float) -> None:
        for e in (atacante, defensor):
            self.pa[e] = self.pa.get(e, P_INICIAL) + Q_KALMAN
            self.pd[e] = self.pd.get(e, P_INICIAL) + Q_KALMAN
        pa, pd = self.pa[atacante], self.pd[defensor]
        innovacion, s = goles - self._mu(atacante, defensor, media), pa + pd + VARIANZA_GOLES
        self.a[atacante] = self.a.get(atacante, 0.0) + pa / s * innovacion
        self.d[defensor] = self.d.get(defensor, 0.0) - pd / s * innovacion
        self.pa[atacante], self.pd[defensor] = pa - pa * pa / s, pd - pd * pd / s

    def despues(self, p: dict) -> None:
        ml, mv = self._medias()
        self._observar(p["local"], p["visitante"], ml, float(p["gl"]))
        self._observar(p["visitante"], p["local"], mv, float(p["gv"]))
        self.n += 1
        self.total_l += p["gl"]
        self.total_v += p["gv"]


CALCULADORES = {c.nombre: c for c in (DescansoCongestion, LocaliaContraida, PiRatings, XgPropio, GlickoIncertidumbre, KalmanAtaqueDefensa)}
