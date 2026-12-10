"""estados.py — estado de un partido: del texto de cada fuente al vocabulario de `partidos_dia` y de vuelta.

Vocabulario de `partidos_dia.status`: `finished`, `scheduled`, `1H`, `HT`, `2H`, `AET`, `PEN`, `PST`, `CANC`, `ABD`, `SUSP`.
LiveScore6 lo entrega en `Eps` («NS», «FT», «HT», «Postp.», «23'», «45+2'»…); api-football en `fixture.status.short` («NS», «1H», «HT», «2H», «ET», «P», «FT», «AET», «PEN», «PST», «CANC», «ABD», «SUSP», «INT», «LIVE»…).
Antes la cascada de fixtures fijaba `NS` y `scheduled` a todo (hallazgo H8 del plan de datos, 2026-12-09): un partido en juego, aplazado o cancelado se veía «no empezado».
"""
from __future__ import annotations

# Estados de api-football con el partido acabado. Una sola lista para resultados y verificación (antes había dos copias).
# El marcador que sirve para comparar con el pronóstico es el de 90 minutos: en AET/PEN sale de `score.fulltime` (`resultados._marcador_de_90`).
TERMINADOS_API = frozenset({"FT", "AET", "PEN"})


def estado_desde_eps(eps: object) -> str:
    """Normaliza el `Eps` de LiveScore6 (o el `short` de api-football) al vocabulario de `partidos_dia`.

    Solo `FT` es 'finished': AET/PEN llevan prórroga o penales y no son comparables con el marcador de 90 minutos."""
    texto = str(eps or "").strip()
    bajo = texto.lower().rstrip(".")
    if bajo in ("ft",):
        return "finished"
    if bajo in ("ns", "", "tbd"):
        return "scheduled"
    if bajo in ("ht", "bt"):
        return "HT"
    if bajo in ("aet", "aot"):
        return "AET"
    if bajo in ("ap", "pen", "aet pen"):
        return "PEN"
    if bajo in ("postp", "postponed", "pst"):
        return "PST"
    if bajo in ("canc", "cancelled", "canceled"):
        return "CANC"
    if bajo in ("aband", "abandoned", "abd"):
        return "ABD"
    if bajo in ("susp", "int", "interrupted", "suspended"):
        return "SUSP"
    if bajo == "1h":
        return "1H"
    if bajo in ("2h", "et", "p", "live"):
        return "2H"
    minuto = "".join(c for c in texto.split("+")[0] if c.isdigit())
    if minuto:
        return "1H" if int(minuto) <= 45 else "2H"
    return "SUSP"


def eps_desde_estado(estado: object) -> str:
    """El camino inverso, para servir desde la base lo que la cascada entrega como `Eps` (`scheduled` → `NS`, `finished` → `FT`; el resto se conserva)."""
    texto = str(estado or "").strip()
    if texto in ("", "scheduled", "NS"):
        return "NS"
    if texto in ("finished", "FT"):
        return "FT"
    return texto
