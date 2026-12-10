"""test_datos_apis_correcciones.py — correcciones de lo que la lectura de las fuentes y de la IA encontró (catálogo de `docs/backend/apis_de_datos/`).

Cada prueba simula el exterior en el límite HTTP (nunca gasta cuota) y falla si se deshace su corrección (mutación comprobada a mano).
Hallazgos: H1 (`last` en top_picks), H4 (clave de caché H2H compartida con dos formas).
"""
from __future__ import annotations

import asyncio

import httpx
import pytest

from backend.api.db.cache import guardar_stats_cache, leer_stats_cache
from backend.api.services import h2h_fetch, top_picks

ERROR_PLAN_GRATIS = {"errors": {"plan": "Free plans do not have access to the Last parameter."}, "response": []}


def _h2h_crudo(n: int = 6) -> list[dict]:
    return [{"fixture": {"date": f"2026-0{i + 1}-01T20:00:00+00:00"}, "goals": {"home": 2, "away": 1},
             "teams": {"home": {"name": "River"}, "away": {"name": "Boca"}}} for i in range(n)]


def _cliente_plan_gratis(peticiones: list[httpx.Request]) -> httpx.AsyncClient:
    """api-football con el plan gratuito: el parámetro `last` se rechaza con HTTP 200 y `errors`."""

    def handler(req: httpx.Request) -> httpx.Response:
        peticiones.append(req)
        if req.url.path.endswith("/fixtures/headtohead"):
            if "last" in req.url.params:
                return httpx.Response(200, json=ERROR_PLAN_GRATIS)
            return httpx.Response(200, json={"errors": [], "response": _h2h_crudo()})
        return httpx.Response(200, json={"errors": [], "response": []})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _candidato() -> dict:
    return {"fixture_id": 1, "season": 2026, "local": "River", "visitante": "Boca", "team_id_local": 10, "team_id_visitante": 20,
            "liga": "La Liga", "league_id": 39, "hora_chile": "16:00", "kick_off_utc": "2026-11-10T20:00:00Z",
            "fecha_db": "20261110", "fecha_display": "10/11/2026", "score_liga": 1}


def test_h1_el_h2h_de_top_picks_no_manda_last_y_no_queda_vacio_con_el_plan_gratis():
    peticiones: list[httpx.Request] = []

    async def correr():
        async with _cliente_plan_gratis(peticiones) as client:
            return await top_picks._score_rapido(client, [_candidato()])

    (item,) = asyncio.run(correr())
    h2h = [r for r in peticiones if r.url.path.endswith("/fixtures/headtohead")]
    assert h2h and all("last" not in r.url.params for r in h2h)
    assert item["tiene_h2h_rapido"] is True


def test_h1_el_h2h_cacheado_de_top_picks_no_manda_last_y_trae_los_mas_recientes_primero(db_session):
    peticiones: list[httpx.Request] = []

    async def correr():
        async with _cliente_plan_gratis(peticiones) as client:
            return await top_picks._h2h_cacheado(db_session, client, 20, 10)

    partidos = asyncio.run(correr())
    assert all("last" not in r.url.params for r in peticiones)
    assert len(partidos) == 6
    fechas = [p["fixture"]["date"] for p in partidos]
    assert fechas == sorted(fechas, reverse=True)


def test_h4_top_picks_y_h2h_fetch_no_comparten_clave_de_cache_con_formas_distintas(db_session):
    # 1) top_picks guarda la forma cruda; h2h_fetch no debe leerla como suya.
    async def correr_top():
        async with _cliente_plan_gratis([]) as client:
            return await top_picks._h2h_cacheado(db_session, client, 10, 20)

    asyncio.run(correr_top())
    assert leer_stats_cache(db_session, "h2h:10-20") is None  # la clave normalizada sigue libre
    # 2) h2h_fetch guarda la forma normalizada; top_picks la lee sin KeyError porque usa otra clave.
    guardar_stats_cache(db_session, "h2h:10-20", "h2h", [{"fecha_iso": "2026-01-01", "local": "A", "visitante": "B", "goles_local": 1, "goles_visitante": 0}])

    async def correr_top_con_cache_ajena():
        async with _cliente_plan_gratis([]) as client:
            return await top_picks._h2h_cacheado(db_session, client, 10, 20)

    partidos = asyncio.run(correr_top_con_cache_ajena())
    assert all("teams" in p for p in partidos)


def test_h4_h2h_fetch_ignora_una_entrada_con_la_forma_cruda_dejada_por_top_picks(db_session, monkeypatch):
    guardar_stats_cache(db_session, "h2h:10-20", "h2h", _h2h_crudo(3))  # estado heredado: la dejó top_picks con la clave compartida
    monkeypatch.setattr(h2h_fetch.settings, "SPORTS_API_KEY", "clave-de-prueba")

    async def correr():
        async with _cliente_plan_gratis([]) as client:
            return await h2h_fetch._apifootball_h2h(client, db_session, 10, 20)

    partidos = asyncio.run(correr())
    assert partidos and all("fecha_iso" in p for p in partidos)


# ---- H2: el plan gratuito rechaza `ids` ----------------------------------------------------------------

def _fixture_apif(fid: int) -> dict:
    return {"fixture": {"id": fid, "status": {"short": "FT"}, "date": "2026-11-10T20:00:00+00:00"},
            "teams": {"home": {"name": "A"}, "away": {"name": "B"}}, "league": {"name": "L"}, "goals": {"home": 1, "away": 0}}


def test_h2_con_el_plan_gratis_un_lote_con_ids_se_reparte_en_consultas_por_id(monkeypatch):
    from backend.api.core.config import settings
    from backend.api.services import resultados

    monkeypatch.setattr(settings, "SPORTS_API_KEY", "clave-de-prueba")
    consultas: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        consultas.append(dict(req.url.params))
        if "ids" in req.url.params:
            return httpx.Response(200, json={"errors": {"plan": "Free plans do not have access to the Ids parameter."}, "response": []})
        return httpx.Response(200, json={"errors": [], "response": [_fixture_apif(int(req.url.params["id"]))]})

    async def correr():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await resultados._consultar_fixtures_apifootball(client, ["1", "2", "3"])

    res = asyncio.run(correr())
    assert sorted(res) == ["1", "2", "3"]  # antes: el lote entero fallaba y no volvía ninguno


def test_h2_el_respaldo_por_id_tiene_tope_para_no_gastar_la_cuota_diaria(monkeypatch):
    from backend.api.core.config import settings
    from backend.api.services import resultados

    monkeypatch.setattr(settings, "SPORTS_API_KEY", "clave-de-prueba")
    consultas: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        consultas.append(dict(req.url.params))
        if "ids" in req.url.params:
            return httpx.Response(200, json={"errors": {"plan": "Free plans do not have access to the Ids parameter."}, "response": []})
        return httpx.Response(200, json={"errors": [], "response": [_fixture_apif(int(req.url.params["id"]))]})

    async def correr():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await resultados._consultar_fixtures_apifootball(client, [str(i) for i in range(1, 21)])

    res = asyncio.run(correr())
    assert len(res) == resultados.MAX_CONSULTAS_POR_ID == 10
    assert sum(1 for c in consultas if "id" in c) == 10


# ---- H3: partidos_dia.apifootball_fixture_id lo escribía nadie -------------------------------------------

def test_h3_resolver_el_id_de_api_football_lo_deja_en_partidos_dia_con_migraciones_reales(base_migrada):
    from backend.api.db import fixture_cache_repo, partidos_repo
    from backend.api.models.partidos import PartidoDia

    with base_migrada()() as db:
        partidos_repo.guardar_partidos_dia(db, "2026-11-10", [{"match_id": "LS-77", "local": "River", "visitante": "Boca", "liga_nombre": "Liga"}])
        assert db.get(PartidoDia, ("2026-11-10", "LS-77")).apifootball_fixture_id is None
        fixture_cache_repo.guardar_fixture_cache(db, "LS-77", "2026-11-10", 987654, league_id=39, season=2026)
        db.expire_all()
        assert db.get(PartidoDia, ("2026-11-10", "LS-77")).apifootball_fixture_id == "987654"


def test_h3_los_fixtures_de_top_picks_guardan_su_id_de_api_football_en_partidos_dia(base_migrada, monkeypatch):
    from backend.api.models.partidos import PartidoDia

    fixtures = [{"fixture": {"id": 4321, "timestamp": 1_794_000_000, "status": {"short": "NS"}}, "league": {"id": 39, "name": "Premier", "logo": ""},
                 "teams": {"home": {"id": 1, "name": "A", "logo": ""}, "away": {"id": 2, "name": "B", "logo": ""}}, "goals": {"home": None, "away": None}}]

    async def falsa(_client, _endpoint):
        return {"response": fixtures}

    monkeypatch.setattr(top_picks, "_apif_get", falsa)
    with base_migrada()() as db:
        asyncio.run(top_picks._traer_y_guardar_fixtures_dia(db, None, "2026-11-10"))
        fila = db.get(PartidoDia, ("2026-11-10", "4321"))
        assert fila is not None and fila.apifootball_fixture_id == "4321"


# ---- H8 / DA-11: la cascada de fixtures conserva el estado real y no inventa la medianoche -----------------

def _stage(eventos: list[dict]) -> list[dict]:
    return [{"Snm": "Liga Uno", "Cnm": "Chile", "Events": eventos}]


def _evento(eid: str, eps: str, esd: str = "202611101500", kick_off: str = "2026-11-10T18:00:00") -> dict:
    return {"Eid": eid, "Eps": eps, "T1": [{"Nm": f"L{eid}"}], "T2": [{"Nm": f"V{eid}"}], "Esd": esd, "kick_off_utc": kick_off}


def test_h8_la_cascada_guarda_el_estado_real_y_no_scheduled_para_todo(base_migrada):
    from backend.api.models.partidos import PartidoDia
    from backend.api.services.gateway_cascada import guardar_stages_en_cache

    with base_migrada()() as db:
        guardar_stages_en_cache(db, "20261110", _stage([_evento("1", "HT"), _evento("2", "Postp."), _evento("3", "Canc."), _evento("4", "NS")]), "livescore6")
        estados = {pid: db.get(PartidoDia, ("2026-11-10", pid)).status for pid in "1234"}
    assert estados == {"1": "HT", "2": "PST", "3": "CANC", "4": "scheduled"}


def test_h8_una_hora_desconocida_se_guarda_vacia_y_una_conocida_sale_del_instante_utc(base_migrada):
    from backend.api.models.partidos import PartidoDia
    from backend.api.services.gateway_cascada import guardar_stages_en_cache

    sin_hora = _evento("5", "NS", esd="202611100000", kick_off="")
    con_hora = _evento("6", "NS", esd="202611100000", kick_off="2026-11-10T03:30:00")  # 00:30 en Chile (UTC−3): una hora real a medianoche
    with base_migrada()() as db:
        guardar_stages_en_cache(db, "20261110", _stage([sin_hora, con_hora]), "api-football")
        assert db.get(PartidoDia, ("2026-11-10", "5")).hora_chile == ""
        assert db.get(PartidoDia, ("2026-11-10", "6")).hora_chile == "00:30"


def test_h8_un_nuevo_guardado_no_hace_retroceder_un_partido_terminado(base_migrada):
    from backend.api.models.partidos import PartidoDia
    from backend.api.services.gateway_cascada import guardar_stages_en_cache

    with base_migrada()() as db:
        guardar_stages_en_cache(db, "20261110", _stage([_evento("7", "FT")]), "livescore6")
        guardar_stages_en_cache(db, "20261110", _stage([_evento("7", "NS")]), "livescore6")
        assert db.get(PartidoDia, ("2026-11-10", "7")).status == "finished"


def test_h8_la_cascada_sirve_desde_la_base_el_estado_real_como_eps(base_migrada):
    from backend.api.services.gateway_cascada import guardar_stages_en_cache
    from backend.api.services.gateway_fuentes import _bd_stages

    with base_migrada()() as db:
        guardar_stages_en_cache(db, "20261110", _stage([_evento("8", "FT"), _evento("9", "NS")]), "livescore6")
        eps = {e["Eid"]: e["Eps"] for s in _bd_stages(db, "20261110") for e in s["Events"]}
    assert eps == {"8": "FT", "9": "NS"}  # antes todo «NS»


def test_h8_bsd_y_api_football_derivan_la_hora_de_chile_del_instante_utc():
    from backend.api.services import gateway_fuentes

    cuerpo_bsd = {"results": [{"id": 1, "league": {"name": "L"}, "event_date": "2026-11-10 18:00:00+00:00", "home_team": {"name": "A"}, "away_team": {"name": "B"}}]}

    async def correr():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=cuerpo_bsd))) as client:
            from backend.api.core.config import settings

            antes, settings.BSD_API_KEY = settings.BSD_API_KEY, "k"
            try:
                return await gateway_fuentes._bsd_stages(client, "20261110")
            finally:
                settings.BSD_API_KEY = antes

    (stage,) = asyncio.run(correr())
    assert stage["Events"][0]["Esd"] == "202611101500"  # 18:00 UTC = 15:00 de Chile en noviembre


# ---- H9 / H10: una sola regla de «hoy en Chile» ------------------------------------------------------------

def test_h10_el_dia_de_cuota_es_el_de_chile_en_verano_y_en_invierno():
    from datetime import datetime

    from backend.api.core.horario import dia_de_cuota

    assert dia_de_cuota(datetime(2026, 12, 10, 2, 30)) == "2026-12-09"   # verano (UTC−3): 23:30 del día 9
    assert dia_de_cuota(datetime(2026, 12, 10, 3, 30)) == "2026-12-10"   # 00:30 del 10
    assert dia_de_cuota(datetime(2026, 6, 10, 3, 30)) == "2026-06-09"    # invierno (UTC−4): 23:30 del 9


def test_h10_los_contadores_de_the_odds_y_el_admin_usan_el_mismo_dia():
    from datetime import datetime, timezone

    from backend.api.core.horario import dia_de_cuota
    from backend.api.services import odds_fetch

    ahora = datetime(2026, 12, 10, 2, 30, tzinfo=timezone.utc)
    assert odds_fetch._clave_consumo_odds(ahora) == f"consumo:the_odds_api:{dia_de_cuota(ahora)}" == "consumo:the_odds_api:2026-12-09"


def test_h9_la_hora_de_chile_de_top_picks_respeta_el_horario_de_verano():
    from backend.api.services import top_picks

    ts_verano = int(datetime_utc(2026, 12, 9, 20, 0).timestamp())    # 17:00 en Chile (UTC−3)
    ts_invierno = int(datetime_utc(2026, 6, 9, 20, 0).timestamp())   # 16:00 en Chile (UTC−4)
    assert top_picks._hora_chile(ts_verano) == "17:00" and top_picks._hora_chile(ts_invierno) == "16:00"


def datetime_utc(*a):
    from datetime import datetime, timezone

    return datetime(*a, tzinfo=timezone.utc)


def test_h9_es_pasada_usa_el_dia_de_chile_con_el_horario_de_verano(base_migrada, monkeypatch):
    from datetime import datetime

    from backend.api.db import partidos_repo
    from backend.api.models.partidos import PartidoDia

    monkeypatch.setattr(partidos_repo, "utc_ahora", lambda: datetime(2026, 12, 10, 3, 30))   # 00:30 del 10 en Chile; con −4 fijo seguía siendo «el 9»
    with base_migrada()() as db:
        partidos_repo.guardar_partidos_sin_retroceso(db, "2026-12-09", [{"match_id": "p1", "local": "A", "visitante": "B", "status": "scheduled"}])
        assert db.get(PartidoDia, ("2026-12-09", "p1")).cache_invalidado == 1   # el día 9 ya es pasado en Chile


# ---- H7: el verificador no manda a api-football un id que quizá es de LiveScore -------------------------------

def _verificar_con(db, partido_id: str):
    from types import SimpleNamespace

    from backend.api.services import resultados, verificacion

    pedidos: list[list[str]] = []

    async def falsa(_client, ids):
        pedidos.append(list(ids))
        return {i: {"status": "FT", "local": "A", "visitante": "B", "liga": "L", "goles_local": 1, "goles_visitante": 0, "fecha": "2026-11-10"} for i in ids}

    async def sin_livescore(self, _client, _v):
        return None

    async def sin_bsd(*_a, **_k):
        return None

    fuente = verificacion.FuenteReal(db, tope_apif=3, tope_fechas=0)
    v = SimpleNamespace(partido_id=partido_id, local="A", visitante="B", fecha_partido="2026-11-10")
    import pytest

    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(resultados, "_consultar_fixtures_apifootball", falsa)
        mp.setattr(resultados, "_bsd_buscar_resultado", sin_bsd)
        mp.setattr(verificacion, "_desde_base", lambda _db, _v: None)
        mp.setattr(verificacion.FuenteReal, "_desde_livescore", sin_livescore)
        resultado = asyncio.run(fuente(object(), v))
    finally:
        mp.undo()
    return pedidos, resultado


def test_h7_un_id_numerico_sin_origen_conocido_no_se_manda_a_api_football(base_migrada):
    with base_migrada()() as db:
        pedidos, resultado = _verificar_con(db, "123456")
    assert pedidos == [] and resultado is None


def test_h7_un_id_de_api_football_confirmado_si_se_consulta(base_migrada):
    from backend.api.db import fixture_cache_repo, partidos_repo

    with base_migrada()() as db:
        partidos_repo.guardar_partidos_dia(db, "2026-11-10", [{"match_id": "LS-1", "local": "A", "visitante": "B"}])
        fixture_cache_repo.guardar_fixture_cache(db, "LS-1", "2026-11-10", 777)
        pedidos, resultado = _verificar_con(db, "LS-1")
    assert pedidos == [["777"]] and resultado["fuente"] == "api-football"


# ---- DA-14: frescura y dispersión de las cuotas (informativas, no cambian el consenso) ------------------------

def test_da14_el_consenso_de_cuotas_guarda_la_dispersion_y_la_ultima_actualizacion():
    from backend.api.services import odds_fetch

    def casa(nombre, h, d, a, actualizada):
        return {"casa": nombre, "local": h, "empate": d, "visit": a, "actualizada": actualizada}

    cuotas = odds_fetch.consenso_cuotas([casa("A", 2.0, 3.4, 3.8, "2026-12-09T10:00:00Z"), casa("B", 2.2, 3.3, 3.5, "2026-12-09T11:30:00Z")])
    assert cuotas["odds_actualizada"] == "2026-12-09T11:30:00Z" and cuotas["odds_dispersion"] > 0
    assert odds_fetch.consenso_cuotas([casa("A", 2.0, 3.4, 3.8, "")])["odds_dispersion"] == 0.0
    assert cuotas["odds_local"] == 2.1   # la mediana no cambia: la dispersión es solo informativa


def test_da14_cuotas_por_casa_lee_last_update_del_mercado():
    from backend.api.services import odds_fetch

    evento = {"home_team": "A", "away_team": "B", "bookmakers": [{"title": "X", "markets": [{"key": "h2h", "last_update": "2026-12-09T09:00:00Z", "outcomes": [
        {"name": "A", "price": 2.0}, {"name": "Draw", "price": 3.3}, {"name": "B", "price": 3.9}]}]}]}
    assert odds_fetch._cuotas_por_casa(evento)[0]["actualizada"] == "2026-12-09T09:00:00Z"


# ---- Mejoras de bajo riesgo (DA-15 y OPORTUNIDADES) ---------------------------------------------------------

def test_bsd_sin_cuotas_no_pide_el_endpoint_de_cuotas(db_session, monkeypatch):
    """El análisis solo usa el xG de BSD: con `con_cuotas=False` no se paga `events/{id}/odds/`."""
    from backend.api.services import gateway_bsd

    pedidas: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        pedidas.append(req.url.path)
        return httpx.Response(200, json={"xg_home": 1.4, "xg_away": 0.9, "odds": {"home_win": 2.0, "draw": 3.3, "away_win": 3.9}})

    async def _id(*_a, **_k):
        return 77

    monkeypatch.setattr(gateway_bsd.settings, "BSD_API_KEY", "x", raising=False)
    monkeypatch.setattr(gateway_bsd, "_bsd_buscar_event_id", _id)

    async def _correr(con_cuotas: bool):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await gateway_bsd.enriquecer_bsd(db_session, client, "A", "B", "2026-12-09", con_cuotas=con_cuotas)

    sin = asyncio.run(_correr(False))
    assert not any(p.endswith("/odds/") for p in pedidas) and sin["xg_local"] == 1.4 and sin["odds_disponibles"] is False
    pedidas.clear()
    con = asyncio.run(_correr(True))
    assert any(p.endswith("/odds/") for p in pedidas) and con["odds_disponibles"] is True


def test_bsd_sigue_la_paginacion_con_tope(monkeypatch):
    from backend.api.services import gateway_fuentes

    monkeypatch.setattr(gateway_fuentes.settings, "BSD_API_KEY", "x", raising=False)
    paginas: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        paginas.append(str(req.url))
        n = len(paginas)
        evento = {"id": n, "home_team": f"L{n}", "away_team": f"V{n}", "event_date": "2026-12-09T20:00:00Z", "league": {"name": "Liga", "country": "X"}}
        return httpx.Response(200, json={"results": [evento], "next": f"https://sports.bzzoiro.com/api/v2/events/?page={n + 1}"})

    async def _correr():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await gateway_fuentes._bsd_stages(client, "20261209")

    stages = asyncio.run(_correr())
    assert len(paginas) == gateway_fuentes.MAX_PAGINAS_BSD            # no sigue sin fin
    assert sum(len(s["Events"]) for s in stages) == gateway_fuentes.MAX_PAGINAS_BSD   # los eventos de todas las páginas


def test_top_picks_reintenta_una_vez_ante_429_de_api_football():
    """`_apif_get` era el único cliente de api-football sin el reintento ante 429 (la cuota por minuto es de 10)."""
    llamadas: list[int] = []

    def handler(_req: httpx.Request) -> httpx.Response:
        llamadas.append(1)
        if len(llamadas) == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={})
        return httpx.Response(200, json={"errors": [], "response": [1]})

    async def _correr():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await top_picks._apif_get(client, "fixtures?date=2026-12-09")

    assert asyncio.run(_correr())["response"] == [1] and len(llamadas) == 2


def test_las_descargas_de_football_data_llevan_pausa(monkeypatch):
    act = pytest.importorskip("backend.scripts.actualizar_resultados_actuales", reason="el script de descarga de football-data no se publica (licencia de los datos)")

    esperas: list[float] = []
    monkeypatch.setattr(act.time, "sleep", esperas.append)

    class _Cliente:
        def get(self, *_a, **_k):
            return type("R", (), {"status_code": 200, "text": "Div\nE0"})()

    assert act.descargar(_Cliente(), "https://x/y.csv") == "Div\nE0"
    assert esperas == [act.PAUSA_ENTRE_DESCARGAS_S]


def test_la_cuota_de_bsd_se_lee_de_las_cabeceras_ratelimit():
    """BSD informa `RateLimit` y `RateLimit-Policy`; el coordinador no veía su cuota diaria (hoja de BSD)."""
    from backend.api.services import ops_senales

    ops_senales.reiniciar_cuotas()
    r = httpx.Response(200, headers={"RateLimit": '"football";r=7213;t=52800', "RateLimit-Policy": '"football";q=7500;w=86400'})
    ops_senales.anotar_cuota_de_respuesta("bsd", r)
    assert ops_senales.instantanea_cuotas()["bsd"]["restante"] == 7213 and ops_senales.instantanea_cuotas()["bsd"]["limite"] == 7500
    ops_senales.reiniciar_cuotas()
    ops_senales.anotar_cuota_de_respuesta("bsd", httpx.Response(200))   # plan de pago: sin cabeceras = ilimitado, no cero
    assert "bsd" not in ops_senales.instantanea_cuotas()


def test_la_razon_de_la_ia_del_canal_no_publica_cifras_sin_respaldo():
    """Hallazgo de la lectura de la IA (DA-18): la razón del canal salía sin depurar y una cifra inventada llegaba a los suscriptores."""
    prompt = "River 1.85 | Emp 3.40 | Boca 4.20  forma 3/5"
    bloques = [
        {"pick": "River", "razon": "River llega con forma 3/5 y cuota 1.85", "confianza": 70},
        {"pick": "Boca", "razon": "Boca tiene 83% de probabilidad de ganar", "confianza": 65},
    ]
    limpios = top_picks._depurar_razones(bloques, prompt)
    assert limpios[0]["razon"] == "River llega con forma 3/5 y cuota 1.85"      # con respaldo: se conserva
    assert limpios[1]["razon"] == "" and limpios[1]["pick"] == "Boca" and limpios[1]["confianza"] == 65   # sin respaldo: solo la razón se quita


def test_da13_el_mercado_totals_da_la_probabilidad_de_mas_de_2_5_sin_margen():
    """`totals` ya llega pagado en la misma respuesta de The Odds API: se lee la línea 2,5 y se ignoran las otras."""
    from backend.api.services import odds_fetch

    def casa(nombre, over, under, punto=2.5):
        return {"title": nombre, "markets": [
            {"key": "h2h", "outcomes": [{"name": "A", "price": 2.0}, {"name": "Draw", "price": 3.4}, {"name": "B", "price": 3.8}]},
            {"key": "totals", "outcomes": [{"name": "Over", "point": punto, "price": over}, {"name": "Under", "point": punto, "price": under}]}]}

    evento = {"home_team": "A", "away_team": "B", "bookmakers": [casa("x", 1.9, 1.9), casa("y", 2.0, 1.8), casa("z", 1.5, 2.6, punto=2.75)]}
    casas = odds_fetch._cuotas_por_casa(evento)
    assert abs(casas[0]["over25"] - 0.5) < 1e-9 and abs(casas[1]["over25"] - (1 / 2.0) / (1 / 2.0 + 1 / 1.8)) < 1e-9
    assert casas[2]["over25"] is None   # la línea 2,75 no es comparable
    res = odds_fetch.consenso_cuotas(casas)
    assert 0.47 < res["over25_mercado"] < 0.5
