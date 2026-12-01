"""Catálogo de partidos de la web: relevancia por id y por nombre base, búsqueda en todas las ligas y
fallback acotado (2026-10-07)."""
from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.api.models  # noqa: F401
from backend.api.core.rate_limit import limiter
from backend.api.db.session import Base, get_db
from backend.api.main import app
from backend.api.models.partidos import PartidoDia
from backend.api.routers import web_catalog

FECHA = "2026-10-07"


def _fila(match_id, liga, local, visitante, codigo=None):
    return PartidoDia(fecha=FECHA, match_id=match_id, liga_slug=liga.lower().replace(" ", "-"), liga_nombre=liga,
                      liga_codigo=codigo, local=local, visitante=visitante, hora_chile="20:00", status="scheduled",
                      cache_invalidado=0, kick_off_utc="2026-10-07T23:00:00Z")


@pytest.fixture()
def sesion():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    yield db
    db.close()


@pytest.fixture()
def cliente(sesion):
    app.dependency_overrides[get_db] = lambda: sesion
    app.state.http_client = httpx.AsyncClient()
    limiter.reset()
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_nombre_base_quita_la_fase():
    assert web_catalog._nombre_base("Liga MX: Apertura") == "liga mx"
    assert web_catalog._nombre_base("Primera A: Clausura") == "primera a"


def test_relevancia_por_nombre_base_por_id_y_excluye_juveniles_y_amistosos():
    es = web_catalog._is_priority
    assert es("Liga MX: Apertura") and es("Liga Profesional Argentina") and es("Primera A: Clausura")
    assert es("Nombre raro", "39")  # id canónico de la Premier League
    assert not es("Premier League")  # ambiguo sin id
    assert not es("Friendlies") and not es("Club Friendlies 2026") and not es("Liga MX Femenil: Apertura")
    assert not es("Primera C") and not es("Serie C: Group A")


def test_prioridad_muestra_solo_relevantes_y_busqueda_abre_todas(cliente, sesion):
    sesion.add_all([
        _fila("1", "Liga MX: Apertura", "Club America", "Chivas"),
        _fila("2", "Primera C", "Liniers", "Cañuelas"),
        _fila("3", "Eliteserien", "Brann", "Viking"),
    ])
    sesion.commit()
    relevantes = cliente.get("/api/v1/web/fixtures", params={"date": "20261007"}).json()
    assert [f["home"]["name"] for f in relevantes["fixtures"]] == ["Club America"] and relevantes["scope"] == "priority"
    busqueda = cliente.get("/api/v1/web/fixtures", params={"date": "20261007", "q": "Brann"}).json()
    assert [f["home"]["name"] for f in busqueda["fixtures"]] == ["Brann"]


def test_dia_sin_ligas_relevantes_usa_fallback_acotado_sin_basura(cliente, sesion):
    sesion.add_all([_fila(str(i), "Eliteserien", f"L{i}", f"V{i}") for i in range(40)]
                   + [_fila("f1", "Friendlies", "A", "B"), _fila("f2", "Liga X Women", "C", "D")])
    sesion.commit()
    r = cliente.get("/api/v1/web/fixtures", params={"date": "20261007", "limit": 100}).json()
    assert r["scope"] == "fallback" and r["total"] == web_catalog.FALLBACK_MAX
    nombres = {f["league"]["name"] for f in r["fixtures"]}
    assert nombres == {"Eliteserien"}  # sin amistosos ni femenino


def _con_fecha(match_id, fecha_guardada, inicio_utc, liga="La Liga"):
    f = _fila(match_id, liga, f"L{match_id}", f"V{match_id}")
    f.fecha, f.kick_off_utc = fecha_guardada, inicio_utc
    return f


def test_un_partido_pertenece_al_dia_de_chile_de_su_inicio_no_a_la_fecha_del_proveedor(cliente, sesion):
    # 22:45 UTC del 16 = 19:45 en Chile (UTC-3) del 16, aunque el proveedor lo guardó con la fecha del 17 (caso medido: 40 de 113 partidos).
    sesion.add_all([_con_fecha("A", "2026-11-17", "2026-11-16T22:45:00"),        # Chile: 16
                    _con_fecha("B", "2026-11-17", "2026-11-17T18:00:00"),        # Chile: 17
                    _con_fecha("C", "2026-11-16", "2026-11-16T15:00:00")])       # Chile: 16
    sesion.commit()
    dia17 = cliente.get("/api/v1/web/fixtures?date=20261117&scope=all").json()
    dia16 = cliente.get("/api/v1/web/fixtures?date=20261116&scope=all").json()
    assert [f["id"] for f in dia17["fixtures"]] == ["B"]                         # el partido del 16 ya no aparece bajo «hoy 17»
    assert sorted(f["id"] for f in dia16["fixtures"]) == ["A", "C"]              # y sí bajo el 16, aunque venga guardado con otra fecha
    assert all(f["date"] == "2026-11-16" for f in dia16["fixtures"])             # la fecha que se muestra es la de Chile
    assert sum(liga["count"] for liga in dia16["leagues"]) == 2 and sum(liga["count"] for liga in dia17["leagues"]) == 1


def test_sin_hora_de_inicio_vale_la_fecha_guardada(cliente, sesion):
    f = _con_fecha("S", "2026-11-17", None)
    f.kick_off_utc = None
    relleno = _con_fecha("R", "2026-11-16", "2026-11-16T15:00:00")      # la fecha 16 ya está en la caché: así el endpoint no sale a consultar fuentes reales
    sesion.add_all([f, relleno]); sesion.commit()
    assert [x["id"] for x in cliente.get("/api/v1/web/fixtures?date=20261117&scope=all").json()["fixtures"]] == ["S"]
    assert [x["id"] for x in cliente.get("/api/v1/web/fixtures?date=20261116&scope=all").json()["fixtures"]] == ["R"]


def test_una_fecha_lejana_sin_cache_no_dispara_la_cascada_de_fuentes_externas(cliente, sesion, monkeypatch):
    """SEC-1: la ruta es publica; pedir fechas lejanas una por una gastaba cuota de pago."""
    from datetime import timedelta

    from backend.api.core import horario
    from backend.api.core.horario import utc_a_chile
    from backend.api.core.tiempo import utc_ahora

    llamadas = []

    async def falsa(db, client, date):
        llamadas.append(date)

    monkeypatch.setattr(web_catalog, "obtener_fixtures_cascada", falsa)
    assert cliente.get("/api/v1/web/fixtures?date=20300101&scope=all").json()["fixtures"] == []
    assert cliente.get("/api/v1/web/fixtures?date=19990101&scope=all").status_code == 200
    assert llamadas == []                                                          # ninguna consulta externa fuera de la ventana
    hoy = utc_a_chile(utc_ahora()).date()
    cliente.get(f"/api/v1/web/fixtures?date={hoy:%Y%m%d}&scope=all")
    cliente.get(f"/api/v1/web/fixtures?date={hoy + timedelta(days=horario.VENTANA_FUENTES_DIAS_ADELANTE):%Y%m%d}&scope=all")
    assert len(llamadas) == 2                                                      # dentro de la ventana sí
    cliente.get(f"/api/v1/web/fixtures?date={hoy + timedelta(days=horario.VENTANA_FUENTES_DIAS_ADELANTE + 1):%Y%m%d}&scope=all")
    assert len(llamadas) == 2                                                      # un dia mas alla, no


def test_fixtures_tiene_limite_de_peticiones():
    from backend.api.core.rate_limit import limiter

    assert [str(x.limit) for x in limiter._route_limits["backend.api.routers.web_catalog.fixtures"]] == ["60 per 1 minute"]


def test_conteo_por_dia_cuenta_relevantes_y_total_solo_desde_la_cache(cliente, sesion):
    sesion.add_all([_fila("c1", "Liga MX: Apertura", "A", "B"), _fila("c2", "Liga MX: Apertura", "C", "D"), _fila("c3", "Club Friendlies", "E", "F")])
    sesion.commit()
    r = cliente.get("/api/v1/web/fixtures/conteo", params={"desde": "20261007", "dias": 3})
    assert r.status_code == 200
    d = r.json()["dias"]
    assert [x["fecha"] for x in d] == ["2026-10-07", "2026-10-08", "2026-10-09"]
    assert d[0] == {"fecha": "2026-10-07", "total": 3, "relevantes": 2}
    assert d[1]["total"] == 0 and d[2]["total"] == 0


def test_conteo_por_dia_valida_los_parametros(cliente):
    assert cliente.get("/api/v1/web/fixtures/conteo", params={"desde": "2026-10-07", "dias": 3}).status_code == 422
    assert cliente.get("/api/v1/web/fixtures/conteo", params={"desde": "20261007", "dias": 99}).status_code == 422
    assert cliente.get("/api/v1/web/fixtures/conteo", params={"desde": "20261340", "dias": 3}).status_code in (400, 422)


def test_las_ligas_del_catalogo_traen_la_muestra_del_modelo(cliente, sesion, monkeypatch):
    from backend.api.services import acierto_por_liga as apl

    sesion.add_all([_fila("m1", "Liga MX: Apertura", "A", "B"), _fila("m2", "Liga Rara", "C", "D")])
    sesion.commit()
    monkeypatch.setattr(apl, "muestras_para", lambda db, ligas: {(nombre, pais): ({"n": 250, "historico": 240, "en_vivo": 10} if nombre == "Liga MX: Apertura" else None) for nombre, pais in ligas})
    ligas = {l["name"]: l for l in cliente.get("/api/v1/web/fixtures", params={"date": "20261007", "scope": "all"}).json()["leagues"]}
    assert ligas["Liga MX: Apertura"]["muestra"] == {"n": 250, "historico": 240, "en_vivo": 10}
    assert ligas["Liga Rara"]["muestra"] is None

