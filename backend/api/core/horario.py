"""horario.py — horas del partido: instante UTC, hora local de Chile y la hora que entrega LiveScore.

Dos defectos reales que corrige (medidos el 2026-11-14 sobre la base):
- `services/gateway_fuentes.UTC_OFFSET = -4` fijo todo el año: Chile cambia de hora (en noviembre es UTC−3).
- LiveScore6 entrega `Esd` (AAAAMMDDHHMMSS) en **UTC+7**, no en hora de Chile: los horarios de la Serie A de la base (00:30, 02:45 y 21:00)
  son 17:30, 19:45 y 14:00 UTC. El colector guardaba esa hora como «hora Chile» y dejaba `kick_off_utc` vacío en el 100 % de las filas desde el 2026-11-08.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TZ_CHILE = ZoneInfo("America/Santiago")
LIVESCORE_UTC_OFFSET_HORAS = 7
FORMATO_UTC = "%Y-%m-%dT%H:%M:%S"
DURACION_PARTIDO_MIN = 140  # 90 de juego + descanso + descuento + margen; la verificación empieza aquí


def a_utc(texto: str | None) -> datetime | None:
    """Lee un instante ISO ('2026-11-14T18:00:00', con o sin 'Z', con o sin espacio) como UTC naive. Devuelve None si no se puede."""
    if not texto:
        return None
    limpio = str(texto).strip().replace(" ", "T").rstrip("Z")[:19]
    try:
        return datetime.strptime(limpio, FORMATO_UTC)
    except ValueError:
        return None


def a_texto_utc(valor: datetime) -> str:
    return valor.strftime(FORMATO_UTC)


def esd_livescore_a_utc(esd: str | None) -> datetime | None:
    """`Esd` de LiveScore6 (AAAAMMDDHHMM[SS], UTC+7) → UTC. None si falta la hora (los 0000 al final de un día sin hora conocida también)."""
    texto = str(esd or "").strip()
    if len(texto) < 12 or not texto[:12].isdigit():
        return None
    try:
        local = datetime.strptime(texto[:12], "%Y%m%d%H%M")
    except ValueError:
        return None
    return local - timedelta(hours=LIVESCORE_UTC_OFFSET_HORAS)


def utc_a_chile(valor: datetime) -> datetime:
    """UTC naive → hora de pared de Chile (con el horario de verano que corresponda a esa fecha)."""
    return valor.replace(tzinfo=timezone.utc).astimezone(TZ_CHILE).replace(tzinfo=None)


def dia_de_cuota(ahora: datetime | None = None) -> str:
    """'YYYY-MM-DD' del día de Chile al que se cargan los topes de cuota. UN solo día para todos los contadores (colector, verificador, The Odds API, agente):
    antes unos usaban el día UTC y otros el de Chile y entre las 21:00 y las 24:00 de Chile el mismo tope se contaba en dos días (H10). `ahora` sin zona es UTC."""
    from backend.api.core.tiempo import utc_ahora

    if ahora is None:
        ahora = utc_ahora()
    if ahora.tzinfo is not None:
        ahora = ahora.astimezone(timezone.utc).replace(tzinfo=None)
    return utc_a_chile(ahora).strftime("%Y-%m-%d")


def hora_chile(inicio_utc: str | None) -> str:
    """'HH:MM' de Chile para un instante UTC ISO; '' si no hay."""
    valor = a_utc(inicio_utc)
    return utc_a_chile(valor).strftime("%H:%M") if valor else ""


def fecha_chile(inicio_utc: str | None) -> str:
    """'YYYY-MM-DD' de Chile para un instante UTC ISO; '' si no hay."""
    valor = a_utc(inicio_utc)
    return utc_a_chile(valor).strftime("%Y-%m-%d") if valor else ""


def inicio_y_hora_chile(esd: str | None, inicio_utc: str | None = None) -> tuple[str, str]:
    """(inicio UTC ISO, 'HH:MM' de Chile) de un evento: usa el instante UTC si la fuente lo trae y, si no, lo deduce del `Esd` de LiveScore."""
    instante = a_utc(inicio_utc) or esd_livescore_a_utc(esd)
    if instante is None:
        return "", ""
    return a_texto_utc(instante), utc_a_chile(instante).strftime("%H:%M")


def esd_chile_de_timestamp(ts: int) -> str:
    """AAAAMMDDHHMM en hora de Chile para un timestamp (sustituye al desfase fijo de −4)."""
    local = utc_a_chile(datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None))
    return local.strftime("%Y%m%d%H%M")


# Solo las fechas cercanas pueden disparar la cascada de fuentes externas (LiveScore se cobra por petición): sin esto, cualquiera sin sesión gastaba cuota pidiendo fechas
# lejanas una por una (revisión de superficie pública, SEC-1, 2026-11-18). Fuera de la ventana solo se sirve lo que ya está en la caché.
VENTANA_FUENTES_DIAS_ATRAS, VENTANA_FUENTES_DIAS_ADELANTE = 3, 14


def dentro_de_la_ventana_de_fuentes(dia: str, ahora_utc: datetime | None = None) -> bool:
    """¿La fecha `YYYY-MM-DD` está entre 3 días antes y 14 después de hoy (en hora de Chile)? `ahora_utc` permite fijar el reloj en las pruebas."""
    from backend.api.core.tiempo import utc_ahora

    hoy = utc_a_chile(ahora_utc if ahora_utc is not None else utc_ahora()).date()
    return -VENTANA_FUENTES_DIAS_ATRAS <= (date.fromisoformat(dia) - hoy).days <= VENTANA_FUENTES_DIAS_ADELANTE


def utc_naive_de(timestamp: int | float) -> datetime:
    """UTC sin zona a partir de un timestamp: igual que el `datetime.utcfromtimestamp` deprecado en Python 3.12 (con zona, `isoformat()` añadiría «+00:00» y cambiaría lo que se guarda)."""
    return datetime.fromtimestamp(timestamp, timezone.utc).replace(tzinfo=None)
