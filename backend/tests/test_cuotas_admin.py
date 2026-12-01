"""Estado y API de los topes de cuota (AUT-35): administradores, validación, confirmación de «sin límite», efecto inmediato y persistencia. Con la base de las migraciones."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.core import cuotas
from backend.api.core.auth_deps import requerir_admin
from backend.api.db.session import get_db
from backend.api.main import app
from backend.api.services import cuotas_admin as ca


@pytest.fixture()
def db(base_migrada, monkeypatch):
    s = base_migrada("head")()
    monkeypatch.setattr(cuotas, "_leer_ajustes", lambda: ca.leer(s))     # la lectura de los topes mira esta misma base de prueba
    cuotas.reiniciar_cache()
    yield s
    s.close()


@pytest.fixture()
def cliente(db):
    app.dependency_overrides[get_db] = lambda: (yield db)
    app.dependency_overrides[requerir_admin] = lambda: {"rol": "admin", "sub": "carla"}
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_sin_registro_valen_los_defectos_y_el_estado_los_muestra_con_su_consumo(db):
    estado = ca.estado_completo(db)
    por_clave = {t["clave"]: t for t in estado["topes"]}
    assert por_clave["colector_peticiones_dia"]["vigente"] == 8 and por_clave["colector_peticiones_dia"]["modo"] == "defecto"
    assert por_clave["bot_partidos_dia"]["hoy"]["gastado"] == 0 and "mensual" in estado["confirmacion_sin_limite"]


def test_fijar_un_tope_vale_enseguida_y_guarda_quien_y_cuando(db):
    ca.fijar(db, "bot_partidos_dia", "limite", "20", "carla")
    assert cuotas.valor("bot_partidos_dia") == 20 and cuotas.modo("bot_partidos_dia") == "limite"
    fila = next(t for t in ca.estado_completo(db)["topes"] if t["clave"] == "bot_partidos_dia")
    assert fila["cambiado_por"] == "carla" and fila["cambiado_en"]


def test_sin_limite_pide_confirmacion_y_con_ella_se_guarda(db):
    with pytest.raises(ValueError, match="confirmación"):
        ca.fijar(db, "colector_peticiones_dia", "sin_limite", None, "carla")
    assert cuotas.valor("colector_peticiones_dia") == 8                       # no cambió nada
    ca.fijar(db, "colector_peticiones_dia", "sin_limite", None, "carla", confirmar_sin_limite=True)
    assert cuotas.es_sin_limite("colector_peticiones_dia")


def test_un_tope_en_cero_es_valido_y_frena_todo(db):
    ca.fijar(db, "apif_referencia_dia", "limite", 0, "carla")
    assert cuotas.valor("apif_referencia_dia") == 0


@pytest.mark.parametrize("valor", [-1, "abc", None, 10 ** 9, "3.5"])
def test_un_valor_invalido_se_rechaza_y_no_cambia_nada(db, valor):
    with pytest.raises(ValueError):
        ca.fijar(db, "bot_partidos_dia", "limite", valor, "carla")
    assert cuotas.valor("bot_partidos_dia") == 40


def test_restablecer_una_o_todas_devuelve_el_defecto(db):
    ca.fijar(db, "bot_partidos_dia", "limite", 5, "carla")
    ca.fijar(db, "ia_hipotesis_dia", "limite", 99, "carla")
    assert ca.restablecer(db, "carla", "bot_partidos_dia")["restablecidos"] == ["bot_partidos_dia"]
    assert cuotas.valor("bot_partidos_dia") == 40 and cuotas.valor("ia_hipotesis_dia") == 99
    ca.restablecer(db, "carla")
    assert cuotas.valor("ia_hipotesis_dia") == 12


def test_el_ajuste_sobrevive_a_una_sesion_nueva(base_migrada):
    fabrica = base_migrada("head")
    with fabrica() as s1:
        ca.fijar(s1, "bot_partidos_dia", "limite", 30, "carla")
    with fabrica() as s2:
        assert ca.leer(s2)["bot_partidos_dia"]["valor"] == 30


def test_el_consumo_de_hoy_lee_lo_que_ya_guardan_los_demas_servicios(db):
    from datetime import datetime

    from backend.api.db.cache import guardar_stats_cache

    dia = datetime.utcnow().strftime("%Y-%m-%d")
    guardar_stats_cache(db, f"consumo:the_odds_api:{dia}", "consumo", {"peticiones": 3, "creditos": 6, "restante_api": "464"}, ttl_horas_override=24)
    db.commit()
    c = ca.consumo_hoy(db)["odds_refresco_dia"]
    assert c["gastado"] == 3 and c["restante_fuente"] == "464"


# ───────────────────────────────────────── API
def test_la_api_lista_fija_valida_y_exige_confirmacion(cliente, db):
    assert any(t["clave"] == "bot_partidos_dia" for t in cliente.get("/api/v1/ops/cuotas").json()["topes"])
    ok = cliente.post("/api/v1/ops/cuotas", json={"clave": "bot_partidos_dia", "modo": "limite", "valor": 30})
    assert ok.status_code == 200 and next(t for t in ok.json()["topes"] if t["clave"] == "bot_partidos_dia")["vigente"] == 30
    assert cliente.post("/api/v1/ops/cuotas", json={"clave": "bot_partidos_dia", "modo": "sin_limite"}).status_code == 422          # sin confirmar
    sl = cliente.post("/api/v1/ops/cuotas", json={"clave": "bot_partidos_dia", "modo": "sin_limite", "confirmar_sin_limite": True})
    assert sl.status_code == 200 and next(t for t in sl.json()["topes"] if t["clave"] == "bot_partidos_dia")["vigente"] is None
    assert cliente.post("/api/v1/ops/cuotas", json={"clave": "bot_partidos_dia", "modo": "limite", "valor": -4}).status_code == 422
    assert cliente.post("/api/v1/ops/cuotas", json={"clave": "no_existe", "modo": "limite", "valor": 4}).status_code == 404
    rest = cliente.post("/api/v1/ops/cuotas", json={"clave": "bot_partidos_dia", "modo": "defecto"})
    assert next(t for t in rest.json()["topes"] if t["clave"] == "bot_partidos_dia")["modo"] == "defecto"


def test_sin_ser_administrador_no_se_puede_ni_leer_ni_cambiar(db):
    app.dependency_overrides[get_db] = lambda: (yield db)
    try:
        c = TestClient(app)
        assert c.get("/api/v1/ops/cuotas").status_code in (401, 403, 422)       # 422: ni siquiera trae credenciales
        assert c.post("/api/v1/ops/cuotas", json={"clave": "bot_partidos_dia", "modo": "limite", "valor": 1}).status_code in (401, 403, 422)
    finally:
        app.dependency_overrides.clear()
