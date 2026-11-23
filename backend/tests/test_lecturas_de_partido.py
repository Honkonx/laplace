"""GET /api/v1/web/partidos/{id}/lecturas: las lecturas guardadas de un partido y su comparación con el resultado real."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.models.partidos import PartidoDia
from backend.api.services import laboratorio_pronosticos as lab


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    lab.asegurar_experimentos_base(s)
    s.commit()
    yield s
    s.close()


@pytest.fixture()
def api(db):
    from backend.api.core.auth_deps import obtener_usuario_opcional
    from backend.api.db.session import get_db
    from backend.api.main import app

    app.dependency_overrides[get_db] = lambda: (yield db)
    app.dependency_overrides[obtener_usuario_opcional] = lambda: {"sub": "admin-prueba", "rol": "admin"}   # los casos de contenido corren como administrador; la política pública se prueba aparte
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def publico(db):
    from backend.api.db.session import get_db
    from backend.api.main import app

    app.dependency_overrides[get_db] = lambda: (yield db)
    yield TestClient(app)                      # sin sesión
    app.dependency_overrides.clear()


def _lectura(db, variante, pid="P1", pick="Local", probs=(0.5, 0.3, 0.2), gl=1.6, gv=1.0):
    lab.registrar_pronostico(db, experimento_codigo=variante if variante in {"laplace_modelo", "ia_simple", "python_baseline", "dixon_coles_historico", "laplace_dc_ensamble"} else "python_baseline",
                             partido_id=pid, fecha_partido="2026-11-20", local="Colo-Colo", visitante="Cobreloa", liga="Chile", fuente="t", variante=variante, corte_datos_en="2026-11-19T00:00:00",
                             pick=pick, prob_local=probs[0], prob_empate=probs[1], prob_visitante=probs[2], goles_local_esperados=gl, goles_visitante_esperados=gv)
    db.commit()


def _partido(db, pid="P1", estado="scheduled", gl=None, gv=None):
    db.add(PartidoDia(fecha="2026-11-20", match_id=pid, liga_nombre="Primera División", local="Colo-Colo", visitante="Cobreloa", status=estado, goles_local=gl, goles_visitante=gv, kick_off_utc="2026-11-20T21:00:00"))
    db.commit()


def test_devuelve_las_lecturas_en_orden_y_con_su_tipo(api, db):
    _partido(db)
    _lectura(db, "ia_simple", pick="empate", probs=(None, None, None))
    _lectura(db, "python_baseline", pick="Colo-Colo")
    _lectura(db, "laplace_modelo")
    d = api.get("/api/v1/web/partidos/P1/lecturas").json()
    assert [x["codigo"] for x in d["lecturas"]] == ["laplace_modelo", "python_baseline", "ia_simple"]
    assert [x["tipo"] for x in d["lecturas"]] == ["modelo", "bot", "ia"]
    assert d["lecturas"][0]["probabilidades"] == {"local": 0.5, "empate": 0.3, "visitante": 0.2} and d["lecturas"][0]["goles_esperados"] == {"local": 1.6, "visitante": 1.0}
    assert d["lecturas"][1]["pick"] == "local"                       # el bot guardó el nombre del equipo: se normaliza a «local»
    assert d["lecturas"][2]["probabilidades"] is None and d["lecturas"][2]["pick"] == "empate"     # la IA no da probabilidades
    assert d["partido"]["local"] == "Colo-Colo" and d["partido"]["liga"] == "Primera División" and d["resultado"] is None
    assert all(x["acerto"] is None for x in d["lecturas"])           # antes del partido nadie acertó ni falló


def test_con_el_resultado_dice_quien_acerto_y_quien_fallo(api, db):
    _partido(db, estado="finished", gl=2, gv=0)
    _lectura(db, "laplace_modelo", pick="Local")
    _lectura(db, "ia_simple", pick="visitante", probs=(None, None, None))
    d = api.get("/api/v1/web/partidos/P1/lecturas").json()
    por = {x["codigo"]: x for x in d["lecturas"]}
    assert d["resultado"] == "local" and d["partido"]["goles"] == {"local": 2, "visitante": 0}
    assert por["laplace_modelo"]["acerto"] is True and por["ia_simple"]["acerto"] is False


def test_una_fuente_aparece_una_sola_vez_y_la_lectura_guardada_no_se_sobrescribe(api, db):
    _partido(db)
    _lectura(db, "laplace_modelo", probs=(0.4, 0.3, 0.3))
    _lectura(db, "laplace_modelo", probs=(0.6, 0.2, 0.2))      # el laboratorio es idempotente: la primera lectura congelada se conserva
    d = api.get("/api/v1/web/partidos/P1/lecturas").json()
    assert len(d["lecturas"]) == 1 and d["lecturas"][0]["probabilidades"]["local"] == 0.4


def test_un_partido_conocido_sin_lecturas_devuelve_la_lista_vacia_sin_inventar(api, db):
    _partido(db, pid="P9")
    d = api.get("/api/v1/web/partidos/P9/lecturas").json()
    assert d["lecturas"] == [] and d["partido"]["id"] == "P9"


def test_un_partido_desconocido_es_404(api):
    assert api.get("/api/v1/web/partidos/NOEXISTE/lecturas").status_code == 404


def test_las_fuentes_que_no_estan_en_el_catalogo_no_salen(api, db):
    _partido(db)
    _lectura(db, "laplace_modelo")
    lab.registrar_pronostico(db, experimento_codigo="human_reference", partido_id="P1", fecha_partido="2026-11-20", local="Colo-Colo", visitante="Cobreloa", fuente="web", variante="human_reference",
                             corte_datos_en="2026-11-19T00:00:00", pick="local", prob_local=0.9, prob_empate=0.05, prob_visitante=0.05)
    db.commit()
    assert [x["codigo"] for x in api.get("/api/v1/web/partidos/P1/lecturas").json()["lecturas"]] == ["laplace_modelo"]


def test_responde_sin_sesion_pero_sin_mostrar_el_contenido_antes_del_partido(publico, db):
    _partido(db)
    _lectura(db, "laplace_modelo")
    _lectura(db, "ia_simple", pick="empate", probs=(None, None, None))
    r = publico.get("/api/v1/web/partidos/P1/lecturas")
    d = r.json()
    assert r.status_code == 200 and d["lecturas"] == [] and d["guardadas"] == 2 and d["restringido"] is True
    assert "0.5" not in r.text and "Modelo propio" not in r.text                     # ni probabilidades ni nombres de las lecturas antes de que termine


def test_con_el_partido_terminado_el_publico_ve_las_lecturas_pero_no_las_referencias(publico, db):
    _partido(db, estado="finished", gl=2, gv=0)
    _lectura(db, "laplace_modelo")
    _lectura(db, "api_football_prediction", pick="local")
    d = publico.get("/api/v1/web/partidos/P1/lecturas").json()
    assert [x["codigo"] for x in d["lecturas"]] == ["laplace_modelo"] and d["guardadas"] == 2 and d["restringido"] is True
    assert d["lecturas"][0]["acerto"] is True


def test_un_usuario_sin_rol_de_administrador_no_ve_las_lecturas_de_un_partido_pendiente(db):
    from backend.api.core.auth_deps import obtener_usuario_opcional
    from backend.api.db.session import get_db
    from backend.api.main import app

    app.dependency_overrides[get_db] = lambda: (yield db)
    app.dependency_overrides[obtener_usuario_opcional] = lambda: {"sub": "ana", "rol": "usuario", "plan": "free"}
    try:
        _partido(db); _lectura(db, "laplace_modelo")
        assert TestClient(app).get("/api/v1/web/partidos/P1/lecturas").json()["lecturas"] == []
    finally:
        app.dependency_overrides.clear()


def test_el_administrador_ve_todo_incluidas_las_referencias_antes_del_partido(api, db):
    _partido(db)
    _lectura(db, "laplace_modelo")
    _lectura(db, "api_football_prediction", pick="local")
    d = api.get("/api/v1/web/partidos/P1/lecturas").json()
    assert {x["codigo"] for x in d["lecturas"]} == {"laplace_modelo", "api_football_prediction"} and d["restringido"] is False


def test_lo_que_el_bot_guardo_con_el_motor_anterior_sale_rotulado_y_sin_goles_esperados(api, db):
    from backend.api.models.predicciones import PronosticoExperimental

    _partido(db)
    _lectura(db, "python_baseline", pick="Local", gl=0.3, gv=0.3)
    _lectura(db, "laplace_modelo")
    db.query(PronosticoExperimental).filter(PronosticoExperimental.variante == "python_baseline").update({"creado_en": "2026-10-05T13:35:46Z"})
    db.commit()
    por = {x["codigo"]: x for x in api.get("/api/v1/web/partidos/P1/lecturas").json()["lecturas"]}
    assert por["python_baseline"]["motor_anterior"] is True and por["python_baseline"]["goles_esperados"] is None
    assert por["laplace_modelo"]["motor_anterior"] is False and por["laplace_modelo"]["goles_esperados"] == {"local": 1.6, "visitante": 1.0}


@pytest.mark.parametrize("estado", ["1H", "HT", "2H", "SUSP"])
def test_un_partido_en_juego_con_marcador_parcial_no_abre_las_lecturas_ni_se_califica(publico, db, estado):
    _partido(db, estado=estado, gl=1, gv=0)
    _lectura(db, "laplace_modelo")
    d = publico.get("/api/v1/web/partidos/P1/lecturas").json()
    assert d["lecturas"] == [] and d["guardadas"] == 1 and d["restringido"] is True
    assert d["resultado"] is None and d["partido"]["goles"] is None          # el marcador parcial tampoco se toma como resultado


@pytest.mark.parametrize("estado", ["finished", "FT", "AET", "PEN"])
def test_con_un_estado_final_el_publico_ve_las_lecturas(publico, db, estado):
    _partido(db, estado=estado, gl=1, gv=0)
    _lectura(db, "laplace_modelo")
    d = publico.get("/api/v1/web/partidos/P1/lecturas").json()
    assert len(d["lecturas"]) == 1 and d["resultado"] == "local" and d["lecturas"][0]["acerto"] is True

