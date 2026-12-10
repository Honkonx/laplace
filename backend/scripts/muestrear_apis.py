"""muestrear_apis.py — una petición por endpoint de cada fuente de datos, con tope por fuente; guarda la respuesta cruda en `.qa/muestras_api/`.

Lo ejecuta QUIEN TIENE LAS CLAVES (están en su `.env`; el asistente no lo lee ni lo ejecuta). Cierra el hueco del inventario: sin una muestra real de cada endpoint la forma de
la respuesta queda «SIN VERIFICAR». Después: `python backend/scripts/inventario_campos_api.py --muestras .qa/muestras_api --salida .qa/inventario.md`.

Gasto (por defecto, el mínimo que da una muestra de cada endpoint que Laplace usa o podría usar):
  api-football 12 de 100 diarias · football-data.org 5 de 10/min · football-data.co.uk 3 descargas · LiveScore6 1 (cobra cada llamada) · BSD 8 ·
  The Odds API 3 (la de cuotas cuesta 2 créditos de 500 al mes) · OddsPapi 3.
`--fuente X` limita a una fuente; `--tope N` cambia el tope de todas; `--simular` no llama a nadie y muestra lo que haría.

Garantías: las claves se leen de las variables de entorno o de `settings` (el `.env`), nunca se imprimen ni se guardan (la URL que se anota no lleva la clave); una petición que
falla se anota y sigue; lo que dependa de un id sacado de una respuesta anterior se salta si esa respuesta no lo trajo.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DESTINO = RAIZ / ".qa" / "muestras_api"
TOPES = {"api-football": 12, "football-data.org": 5, "football-data.co.uk": 3, "livescore6": 1, "bsd": 8, "the-odds-api": 3, "oddspapi": 3}
PAUSA_SEGUNDOS = {"api-football": 7.0, "football-data.org": 7.0, "oddspapi": 1.0}   # api-football: 10/min en el plan gratis; football-data.org: 10/min
# Variable de configuración (settings/entorno) de cada fuente; football-data.co.uk no lleva clave.
VARIABLES = {"api-football": "SPORTS_API_KEY", "football-data.org": "FOOTBALL_DATA_KEY", "livescore6": "LIVESCORE6_KEY", "bsd": "BSD_API_KEY",
             "the-odds-api": "THE_ODDS_API_KEY", "oddspapi": "ODDSPAPI_SHARP_KEY"}
Abrir = Callable[[urllib.request.Request], tuple[int, dict, bytes]]


@dataclass(frozen=True)
class Peticion:
    fuente: str
    id: str
    url: str                      # puede llevar {fixture}, {evento}, {hoy}
    params: tuple = ()
    depende_de: str | None = None  # clave del contexto que debe existir (id sacado de una respuesta previa)
    guarda: tuple = ()             # (clave, ruta separada por puntos) que se extrae de la respuesta para las siguientes
    nota: str = ""


@dataclass
class Informe:
    hechas: list = field(default_factory=list)
    saltadas: list = field(default_factory=list)
    fallidas: list = field(default_factory=list)


PETICIONES: tuple[Peticion, ...] = (
    Peticion("api-football", "status", "https://v3.football.api-sports.io/status", nota="no cuenta contra la cuota"),
    Peticion("api-football", "fixtures_fecha", "https://v3.football.api-sports.io/fixtures", (("date", "2024-08-17"),), guarda=(("fixture", "response.0.fixture.id"),), nota="el plan gratis da temporadas 2022-2024"),
    Peticion("api-football", "headtohead", "https://v3.football.api-sports.io/fixtures/headtohead", (("h2h", "33-34"),)),
    Peticion("api-football", "teams_statistics", "https://v3.football.api-sports.io/teams/statistics", (("league", "39"), ("season", "2024"), ("team", "33"))),
    Peticion("api-football", "standings", "https://v3.football.api-sports.io/standings", (("league", "39"), ("season", "2024"))),
    Peticion("api-football", "odds", "https://v3.football.api-sports.io/odds", (("fixture", "{fixture}"),), depende_de="fixture"),
    Peticion("api-football", "predictions", "https://v3.football.api-sports.io/predictions", (("fixture", "{fixture}"),), depende_de="fixture"),
    Peticion("api-football", "fixtures_id", "https://v3.football.api-sports.io/fixtures", (("id", "{fixture}"),), depende_de="fixture"),
    Peticion("api-football", "lineups", "https://v3.football.api-sports.io/fixtures/lineups", (("fixture", "{fixture}"),), depende_de="fixture"),
    Peticion("api-football", "events", "https://v3.football.api-sports.io/fixtures/events", (("fixture", "{fixture}"),), depende_de="fixture"),
    Peticion("api-football", "statistics", "https://v3.football.api-sports.io/fixtures/statistics", (("fixture", "{fixture}"),), depende_de="fixture"),
    Peticion("api-football", "injuries", "https://v3.football.api-sports.io/injuries", (("fixture", "{fixture}"),), depende_de="fixture"),
    Peticion("football-data.org", "standings", "https://api.football-data.org/v4/competitions/PL/standings"),
    Peticion("football-data.org", "matches", "https://api.football-data.org/v4/competitions/PL/matches", (("status", "FINISHED"),), guarda=(("partido_fd", "matches.0.id"),)),
    Peticion("football-data.org", "scorers", "https://api.football-data.org/v4/competitions/PL/scorers"),
    Peticion("football-data.org", "teams", "https://api.football-data.org/v4/competitions/PL/teams"),
    Peticion("football-data.org", "head2head", "https://api.football-data.org/v4/matches/{partido_fd}/head2head", depende_de="partido_fd"),
    Peticion("football-data.co.uk", "csv_liga", "https://www.football-data.co.uk/mmz4281/2425/E0.csv"),
    Peticion("football-data.co.uk", "csv_new", "https://www.football-data.co.uk/new/ARG.csv"),
    Peticion("football-data.co.uk", "notes", "https://www.football-data.co.uk/notes.txt"),
    Peticion("livescore6", "list_by_date", "https://livescore6.p.rapidapi.com/matches/v2/list-by-date", (("Category", "soccer"), ("Date", "{hoy}")), nota="cobra cada llamada"),
    Peticion("bsd", "events", "https://sports.bzzoiro.com/api/v2/events/", (("limit", "5"),), guarda=(("evento", "results.0.id"),)),
    Peticion("bsd", "events_finished", "https://sports.bzzoiro.com/api/v2/events/", (("status", "finished"), ("limit", "5"))),
    Peticion("bsd", "event_detalle", "https://sports.bzzoiro.com/api/v2/events/{evento}/", depende_de="evento"),
    Peticion("bsd", "event_odds", "https://sports.bzzoiro.com/api/v2/events/{evento}/odds/", depende_de="evento"),
    Peticion("bsd", "event_availability", "https://sports.bzzoiro.com/api/v2/events/{evento}/availability/", depende_de="evento"),
    Peticion("bsd", "predictions", "https://sports.bzzoiro.com/api/v2/predictions/", (("limit", "5"),)),
    Peticion("bsd", "teams", "https://sports.bzzoiro.com/api/v2/teams/", (("limit", "5"),)),
    Peticion("bsd", "leagues", "https://sports.bzzoiro.com/api/v2/leagues/", (("limit", "5"),)),
    Peticion("the-odds-api", "sports", "https://api.the-odds-api.com/v4/sports/", nota="gratis"),
    Peticion("the-odds-api", "events", "https://api.the-odds-api.com/v4/sports/soccer_epl/events", nota="gratis"),
    Peticion("the-odds-api", "odds_h2h_totals", "https://api.the-odds-api.com/v4/sports/soccer_epl/odds", (("regions", "eu"), ("markets", "h2h,totals")), nota="2 créditos"),
    Peticion("oddspapi", "account", "https://api.oddspapi.io/v4/account"),
    Peticion("oddspapi", "sports", "https://api.oddspapi.io/v4/sports"),
    Peticion("oddspapi", "bookmakers", "https://api.oddspapi.io/v4/bookmakers"),
)


def cabeceras_de(fuente: str, clave: str) -> dict[str, str]:
    return {
        "api-football": {"x-apisports-key": clave},
        "football-data.org": {"X-Auth-Token": clave},
        "livescore6": {"x-rapidapi-key": clave, "x-rapidapi-host": "livescore6.p.rapidapi.com"},
        "bsd": {"Authorization": f"Token {clave}"},
    }.get(fuente, {})


_CAMPOS_PERSONALES = re.compile(rb'("(?:api_?key|email|password|token|secret|subscription_id)"\s*:\s*)"[^"]*"', re.IGNORECASE)


def redactar_cuerpo(cuerpo: bytes, clave: str | None) -> bytes:
    """Una respuesta puede devolver la propia clave o el correo de la cuenta (OddsPapi `/account` lo hace, 2026-12-09): nunca se guardan."""
    if clave:
        cuerpo = cuerpo.replace(clave.encode("utf-8"), b"<clave>")
    return _CAMPOS_PERSONALES.sub(rb'\g<1>"<redactado>"', cuerpo)


def parametros_de_clave(fuente: str, clave: str) -> tuple:
    return {"the-odds-api": (("apiKey", clave),), "oddspapi": (("apiKey", clave),)}.get(fuente, ())


def _extraer(cuerpo: object, ruta: str):
    for paso in ruta.split("."):
        try:
            cuerpo = cuerpo[int(paso)] if isinstance(cuerpo, list) else cuerpo[paso]
        except (KeyError, IndexError, TypeError, ValueError):
            return None
    return cuerpo


def _abrir_real(req: urllib.request.Request) -> tuple[int, dict, bytes]:
    try:
        with urllib.request.urlopen(req, timeout=30) as r:   # noqa: S310 — URL https fija del catálogo
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()


def _sin_clave(texto: str, clave: str) -> str:
    return texto.replace(urllib.parse.quote(clave, safe=""), "<clave>").replace(clave, "<clave>") if clave else texto


def muestrear(peticiones, claves: dict[str, str], destino: Path, topes: dict[str, int], abrir: Abrir = _abrir_real, hoy: str | None = None,
              dormir: Callable[[float], None] = time.sleep, simular: bool = False) -> Informe:
    """Hace a lo más `topes[fuente]` peticiones por fuente, en el orden dado, y guarda cada respuesta cruda en `destino`. Devuelve qué se hizo, qué se saltó y qué falló."""
    informe = Informe()
    hoy = hoy or date.today().strftime("%Y%m%d")
    contexto: dict[str, object] = {}
    gastadas: dict[str, int] = {}
    destino.mkdir(parents=True, exist_ok=True)
    for p in peticiones:
        if gastadas.get(p.fuente, 0) >= topes.get(p.fuente, 0):
            informe.saltadas.append((p.fuente, p.id, "tope de la fuente"))
            continue
        if p.depende_de and p.depende_de not in contexto:
            informe.saltadas.append((p.fuente, p.id, f"falta {p.depende_de} (la respuesta previa no lo trajo)"))
            continue
        clave = claves.get(p.fuente, "")
        if p.fuente in VARIABLES and not clave:
            informe.saltadas.append((p.fuente, p.id, f"sin clave ({VARIABLES[p.fuente]})"))
            continue
        valores = {**{k: str(v) for k, v in contexto.items()}, "hoy": hoy}
        url = p.url.format(**valores)
        params = tuple((k, str(v).format(**valores)) for k, v in p.params) + parametros_de_clave(p.fuente, clave)
        completa = url + ("?" + urllib.parse.urlencode(params) if params else "")
        anotada = _sin_clave(completa, clave)
        if simular:
            informe.hechas.append((p.fuente, p.id, anotada, "simulada"))
            gastadas[p.fuente] = gastadas.get(p.fuente, 0) + 1
            continue
        if gastadas.get(p.fuente):
            dormir(PAUSA_SEGUNDOS.get(p.fuente, 0.0))
        gastadas[p.fuente] = gastadas.get(p.fuente, 0) + 1
        req = urllib.request.Request(completa, headers={"Accept": "application/json,text/csv,*/*", "User-Agent": "Laplace-muestreo/1.0", **cabeceras_de(p.fuente, clave)})
        try:
            estado, cabeceras, cuerpo = abrir(req)
        except Exception as exc:   # noqa: BLE001 — una fuente caída no detiene el muestreo de las demás
            informe.fallidas.append((p.fuente, p.id, _sin_clave(f"{type(exc).__name__}: {exc}", clave)))
            continue
        cuerpo = redactar_cuerpo(cuerpo, clave)
        extension = "json" if cuerpo.lstrip()[:1] in (b"{", b"[") else "txt"
        (destino / f"{p.fuente}__{p.id}.{extension}").write_bytes(cuerpo)
        cuota = {k: v for k, v in cabeceras.items() if any(s in k.lower() for s in ("ratelimit", "requests", "remaining", "retry"))}
        (destino / f"{p.fuente}__{p.id}.meta.json").write_text(json.dumps({"url": anotada, "estado": estado, "bytes": len(cuerpo), "cuota": cuota, "nota": p.nota}, ensure_ascii=False, indent=2), encoding="utf-8")
        informe.hechas.append((p.fuente, p.id, anotada, str(estado)))
        if extension == "json" and estado < 400:
            try:
                datos = json.loads(cuerpo)
            except ValueError:
                continue
            for nombre, ruta in p.guarda:
                valor = _extraer(datos, ruta)
                if valor is not None:
                    contexto[nombre] = valor
    return informe


def claves_del_entorno() -> dict[str, str]:
    """Las claves de las variables de entorno o, si faltan, del `.env` vía `settings`. Nunca se imprimen."""
    import os

    claves = {f: os.environ.get(v, "") for f, v in VARIABLES.items()}
    if not all(claves.values()):
        sys.path.insert(0, str(RAIZ))
        from backend.api.core.config import settings

        for fuente, variable in VARIABLES.items():
            claves[fuente] = claves[fuente] or str(getattr(settings, variable, "") or "")
    return claves


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fuente", choices=sorted(TOPES), help="solo esta fuente")
    ap.add_argument("--tope", type=int, help="peticiones máximas por fuente (sustituye a los topes por defecto)")
    ap.add_argument("--destino", type=Path, default=DESTINO)
    ap.add_argument("--simular", action="store_true", help="no llama a nadie: muestra qué pediría")
    args = ap.parse_args(argv)
    topes = {f: (args.tope if args.tope is not None else t) for f, t in TOPES.items() if not args.fuente or f == args.fuente}
    peticiones = [p for p in PETICIONES if p.fuente in topes]
    informe = muestrear(peticiones, claves_del_entorno(), args.destino, topes, simular=args.simular)
    for fuente, ident, url, estado in informe.hechas:
        print(f"[{estado}] {fuente}/{ident}  {url}")
    for fuente, ident, motivo in informe.saltadas:
        print(f"[saltada] {fuente}/{ident}: {motivo}")
    for fuente, ident, motivo in informe.fallidas:
        print(f"[FALLÓ] {fuente}/{ident}: {motivo}")
    print(f"\n{len(informe.hechas)} hechas, {len(informe.saltadas)} saltadas, {len(informe.fallidas)} fallidas. Muestras en {args.destino}")
    return 0 if not informe.fallidas else 1


if __name__ == "__main__":
    sys.exit(main())
