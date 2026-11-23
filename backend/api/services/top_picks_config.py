"""services/top_picks_config.py — constantes de configuración de los Top Picks (plan A, ING-1).

Se sacaron de `top_picks.py` (620 líneas) sin cambiar un valor: la URL de API-Football, la zona horaria, los umbrales, los topes y las tablas de ligas. `top_picks.py` las reexporta
con los mismos nombres, así que `top_picks.LIGAS_OK`, `top_picks.CAP_ANALIZADOS`, etc. siguen existiendo (y las pruebas pueden parchearlas ahí, donde las usan las funciones).
"""
from __future__ import annotations

from zoneinfo import ZoneInfo

APIF_BASE = "https://v3.football.api-sports.io"
TZ_CHILE = ZoneInfo("America/Santiago")
UTC_OFFSET_CHILE = -4  # conservador (Chile UTC-3/-4 según horario de verano)

UMBRAL_PUBLICAR = 55  # score mínimo histórico; solo se conserva para mensajes y compatibilidad
UMBRAL_BAJA_CONFIANZA = 65
CAP_CANDIDATOS = 10
CAP_SCORING = 5
CAP_ANALIZADOS = 5



LIGAS_PREMIUM = {39, 140, 135, 78, 61, 2, 3, 848, 253, 262, 71, 128}
LIGAS_STANDARD = {
    88, 94, 203, 307, 72, 13, 11, 98, 188, 196, 136, 137, 40, 41, 79,
    65, 66, 103, 113, 119, 333, 239, 132, 200, 73,
}
LIGAS_OK = LIGAS_PREMIUM | LIGAS_STANDARD

LIGA_SLUG_POR_ID = {
    39: "premier", 140: "laliga", 135: "seriea", 78: "bundesliga", 61: "ligue1",
    2: "champions", 3: "europa", 848: "conference", 88: "eredivisie",
    94: "primeirliga", 203: "superlig", 307: "saudipro", 253: "mls", 262: "ligamx",
    13: "libertadores", 11: "sudamericana", 132: "copa_colombia", 200: "botola_pro",
    73: "copa_nordeste",
}
