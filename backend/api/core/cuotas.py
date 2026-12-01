"""core/cuotas.py — registro ÚNICO de los topes de consumo de las fuentes externas y de los volúmenes automáticos.

Antes cada tope vivía en un sitio (variables de entorno sueltas, constantes en el código, campos de `config.py`) y casi todos pedían editar el `.env` y reiniciar. Muchos planes de las fuentes son
mensuales y no cobran por consumo, así que quien administra la instalación debe poder ajustarlos: un número, o «sin límite».

Precedencia al leer un tope: **ajuste guardado en la base** (`ops_estado`, clave `cuotas`, lo escriben `laplace cuotas` y el dashboard) > variable de entorno / valor de `config.py` > valor por
defecto del código. Con los defectos el comportamiento es el de siempre. «Sin límite» devuelve `SIN_LIMITE`: no apaga los avisos de cuota baja, el apartado de un proveedor que responde 429 o 402
ni los circuit breakers (eso vive en otro sitio y no depende de estos topes). La lectura nunca falla ni bloquea: sin base o con un ajuste corrupto vale el defecto.
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass

log = logging.getLogger("laplace.cuotas")
SIN_LIMITE = 10 ** 9
CLAVE_ESTADO = "cuotas"
MODOS = ("limite", "sin_limite")
MAXIMO = 1_000_000
_TTL_S = 5.0


@dataclass(frozen=True)
class Tope:
    clave: str
    fuente: str            # quién cobra o limita: the-odds-api, football-data, livescore6, api-football, ia, bot
    nombre: str            # texto corto para la pantalla y la terminal
    unidad: str            # peticiones | partidos | hipotesis | fechas
    periodo: str           # dia | corrida | ciclo
    defecto: int
    entorno: str | None = None      # variable de entorno que ya existía
    settings: str | None = None     # campo de `core/config.py` que ya existía


TOPES: tuple[Tope, ...] = (
    Tope("odds_peticiones_dia", "the-odds-api", "Cuotas de The Odds API: total del día (refresco y análisis del bot)", "peticiones", "dia", 8, entorno="LAPLACE_ODDS_MAX_DIA"),
    Tope("odds_refresco_dia", "the-odds-api", "Cuotas de la liga (solo el refresco)", "peticiones", "dia", 4, entorno="LAPLACE_REFRESCO_ODDS_MAX_DIA"),
    Tope("standings_refresco_dia", "football-data", "Tablas de posiciones (refresco)", "peticiones", "dia", 12, entorno="LAPLACE_REFRESCO_STANDINGS_MAX_DIA"),
    Tope("colector_peticiones_dia", "livescore6", "Resultados: colector y verificador", "peticiones", "dia", 8, entorno="LAPLACE_COLECTOR_MAX_PETICIONES_DIA"),
    Tope("livescore_fechas_corrida", "livescore6", "Fechas de resultados por corrida del verificador", "fechas", "corrida", 3),
    Tope("apif_consultas_corrida", "api-football", "Consultas por corrida del verificador", "peticiones", "corrida", 5),
    Tope("apif_referencia_dia", "api-football", "Pronósticos de referencia de API-Football", "peticiones", "dia", 20),
    Tope("ia_hipotesis_dia", "ia", "Hipótesis de la IA simple por día", "hipotesis", "dia", 12, settings="AGENTE_CICLO_IA_POR_DIA"),
    Tope("ia_hipotesis_ciclo", "ia", "Hipótesis de la IA simple por ciclo del agente", "hipotesis", "ciclo", 2, settings="AGENTE_CICLO_IA_POR_CICLO"),
    Tope("ia_partidos_top_picks", "ia", "Partidos con IA en Top Picks", "partidos", "dia", 5, settings="LAB_IA_SIMPLE_MAX_PARTIDOS"),
    Tope("bot_partidos_dia", "bot", "Partidos que el bot analiza al día", "partidos", "dia", 40),
)
_POR_CLAVE = {t.clave: t for t in TOPES}
_cache: dict = {"hasta": 0.0, "valor": {}}


def tope(clave: str) -> Tope:
    return _POR_CLAVE[clave]   # KeyError si no existe: un nombre mal escrito debe notarse


def reiniciar_cache() -> None:
    _cache.update(hasta=0.0, valor={})


def _leer_ajustes() -> dict:
    """Los ajustes guardados en la base, con una caché corta. Cualquier fallo → sin ajustes."""
    ahora = time.monotonic()
    if ahora < _cache["hasta"]:
        return _cache["valor"]
    valor: dict = {}
    try:
        from backend.api.db.session import SessionLocal
        from backend.api.services import ops_senales

        db = SessionLocal()
        try:
            leido, _ = ops_senales.leer_estado(db, CLAVE_ESTADO)
            valor = leido if isinstance(leido, dict) else {}
        finally:
            db.close()
    except Exception:  # noqa: BLE001 — leer un tope nunca puede tumbar el flujo que lo consulta
        log.debug("cuotas: no se pudo leer el ajuste guardado; valen los valores por defecto", exc_info=True)
        valor = {}
    _cache.update(hasta=ahora + _TTL_S, valor=valor)
    return valor


def _numero(texto: object) -> int | None:
    try:
        n = int(str(texto).strip())
    except (TypeError, ValueError):
        return None
    return n if 0 <= n <= MAXIMO else None


def _base(t: Tope) -> int:
    """Lo que vale sin ajuste: el campo de `config.py`, la variable de entorno o el defecto del código."""
    if t.settings:
        from backend.api.core.config import settings

        n = _numero(getattr(settings, t.settings, None))
        if n is not None:
            return n
    if t.entorno:
        n = _numero(os.getenv(t.entorno))
        if n is not None:
            return n
    return t.defecto


def modo(clave: str) -> str:
    """`sin_limite`, `limite` (ajustado por el usuario) o `defecto`."""
    ajuste = _leer_ajustes().get(tope(clave).clave)
    if isinstance(ajuste, dict):
        if ajuste.get("modo") == "sin_limite":
            return "sin_limite"
        if ajuste.get("modo") == "limite" and _numero(ajuste.get("valor")) is not None:
            return "limite"
    return "defecto"


def valor(clave: str) -> int:
    """El tope vigente (entero; `SIN_LIMITE` si el usuario lo dejó sin límite)."""
    t = tope(clave)
    ajuste = _leer_ajustes().get(clave)
    if isinstance(ajuste, dict):
        if ajuste.get("modo") == "sin_limite":
            return SIN_LIMITE
        n = _numero(ajuste.get("valor")) if ajuste.get("modo") == "limite" else None
        if n is not None:
            return n
    return _base(t)


def es_sin_limite(clave: str) -> bool:
    return valor(clave) >= SIN_LIMITE


def validar(clave: str, modo_nuevo: str, valor_nuevo: object = None) -> dict:
    """El ajuste normalizado que se puede guardar, o `ValueError` con el motivo (lo usan la API y la terminal)."""
    tope(clave)
    if modo_nuevo not in MODOS:
        raise ValueError(f"modo inválido: {modo_nuevo!r}; usa {' o '.join(MODOS)}")
    if modo_nuevo == "sin_limite":
        return {"modo": "sin_limite"}
    n = _numero(valor_nuevo)
    if n is None:
        raise ValueError(f"el valor debe ser un entero entre 0 y {MAXIMO}")
    return {"modo": "limite", "valor": n}


def catalogo() -> list[dict]:
    """Cada tope con su valor vigente y de dónde sale (para la terminal y el dashboard)."""
    salida = []
    for t in TOPES:
        m = modo(t.clave)
        v = valor(t.clave)
        salida.append({"clave": t.clave, "fuente": t.fuente, "nombre": t.nombre, "unidad": t.unidad, "periodo": t.periodo, "defecto": _base(t),
                       "vigente": None if v >= SIN_LIMITE else v, "modo": m})
    return salida
