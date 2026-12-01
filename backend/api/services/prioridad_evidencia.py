"""services/prioridad_evidencia.py — «los mejor evaluados primero».

Ordena ligas (y, con ellas, sus partidos) por la evidencia que el sistema ya tiene de lo bien que las pronostica: la medición histórica fuera de muestra si está en la instalación y, si no, los
pronósticos en vivo ya verificados (`acierto_por_liga`). El puntaje es la ventaja del log loss sobre repartir por igual (ln 3), encogida por el tamaño de la muestra (n / (n + 30)) para que
cinco partidos no pesen como quinientos. Tres grupos, en este orden: con evidencia suficiente y ventaja positiva; sin evidencia suficiente (una liga que aún no se conoce puede ser buena);
y con evidencia suficiente pero sin ventaja. **Nunca se excluye una liga**: solo se ordena. Alternativa descartada: dejar a las ligas sin evidencia al final de todo, que castigaría a una liga nueva
tanto como a una que ya se sabe mala.
"""
from __future__ import annotations

import logging
import math
import unicodedata
from collections.abc import Callable, Iterable

log = logging.getLogger("laplace.prioridad_evidencia")
MIN_N = 30
ENCOGIMIENTO = 30.0
LOG_LOSS_AL_AZAR = math.log(3)
GRUPO_BUENAS, GRUPO_SIN_EVIDENCIA, GRUPO_SIN_VENTAJA = 0, 1, 2


def _clave(nombre: str | None) -> str:
    texto = unicodedata.normalize("NFD", (nombre or "").strip().lower())
    return "".join(c for c in texto if c.isalnum())


def puntaje(n: int, log_loss: float) -> float:
    """Ventaja sobre repartir por igual, encogida por el tamaño de la muestra."""
    return (LOG_LOSS_AL_AZAR - log_loss) * n / (n + ENCOGIMIENTO)


def _de_entrada(entrada: dict, origen: str) -> tuple[int, float, str]:
    return int(entrada.get("n") or 0), float(entrada["log_loss"]), origen


def ranking_desde(historico: Iterable[dict] | None, en_vivo: Iterable[dict] | None) -> dict[str, dict]:
    """Por liga (nombre normalizado): grupo, puntaje, n y de dónde sale. Prefiere la medición histórica cuando es suficiente."""
    mejor: dict[str, tuple[int, float, str]] = {}
    for origen, filas in (("en vivo", en_vivo), ("histórico", historico)):    # el histórico, al final, pisa al vivo si ambos alcanzan
        for fila in filas or []:
            try:
                n, ll, _ = _de_entrada(fila, origen)
            except (KeyError, TypeError, ValueError):
                continue
            llave = _clave(fila.get("liga"))
            previo = mejor.get(llave)
            if not llave or n <= 0:
                continue
            if previo is None or (n >= MIN_N and (previo[0] < MIN_N or origen == "histórico")) or (previo[0] < MIN_N and n > previo[0]):
                mejor[llave] = (n, ll, origen)
    salida: dict[str, dict] = {}
    for llave, (n, ll, origen) in mejor.items():
        p = puntaje(n, ll)
        grupo = GRUPO_SIN_EVIDENCIA if n < MIN_N else (GRUPO_BUENAS if p > 0 else GRUPO_SIN_VENTAJA)
        salida[llave] = {"grupo": grupo, "puntaje": round(p, 5), "n": n, "origen": origen, "log_loss": round(ll, 5)}
    return salida


def ranking(db) -> dict[str, dict]:
    """El ranking de las ligas con lo que hay hoy en la instalación. Nunca falla: sin datos devuelve {} (y se conserva el orden original)."""
    try:
        from backend.api.services import acierto_por_liga

        r = acierto_por_liga.por_liga(db)
        vivo = r["en_vivo"].get("ligas") if r["en_vivo"].get("disponible") else None
        hist = r["historico"].get("ligas") if r["historico"].get("disponible") else None
        return ranking_desde(hist, vivo)
    except Exception:  # noqa: BLE001 — ordenar por evidencia es una mejora: sin ella todo sigue en el orden de siempre
        log.debug("prioridad_evidencia: sin ranking; se conserva el orden original", exc_info=True)
        return {}


def clave_de_orden(liga: str | None, ranking_ligas: dict[str, dict]) -> tuple[int, float]:
    info = ranking_ligas.get(_clave(liga))
    if info is None:
        return (GRUPO_SIN_EVIDENCIA, 0.0)
    return (info["grupo"], -info["puntaje"])


def ordenar(items: Iterable, ranking_ligas: dict[str, dict], liga_de: Callable) -> list:
    """Los mismos elementos, con los de las ligas mejor evaluadas primero. Estable: dentro de una misma liga se conserva el orden que traían."""
    return sorted(items, key=lambda x: clave_de_orden(liga_de(x), ranking_ligas))
