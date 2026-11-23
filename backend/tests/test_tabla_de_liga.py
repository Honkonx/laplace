"""GET /api/v1/ligas/{slug}: la tabla actual de una liga con modelo propio, sin simular ni gastar cuota."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api.services import simulador_propio


@pytest.fixture()
def cliente(monkeypatch):
    monkeypatch.setattr(simulador_propio, "temporadas_de_liga", lambda codigo, partidos=None: ["2026/2027", "2025/2026"])   # sin cargar los datos reales (10 s)
    return TestClient(app)


def _base(**extra):
    return {"ok": True, "temporada": "2026/2027", "datos_hasta": "2026-11-08", "partidos_jugados": 6,
            "pendientes": [{"local": "A", "visitante": "B"}] * 4,
            "tabla": [{"equipo": "A", "pj": 3, "pts": 4, "gf": 5, "gc": 4}, {"equipo": "B", "pj": 3, "pts": 7, "gf": 6, "gc": 2}, {"equipo": "C", "pj": 3, "pts": 4, "gf": 4, "gc": 2}],
            "equipos_poca_historia": ["C"], **extra}


def test_devuelve_la_tabla_ordenada_por_puntos_diferencia_y_goles(cliente, monkeypatch):
    monkeypatch.setattr(simulador_propio, "preparar", lambda codigo: _base())
    r = cliente.get("/api/v1/ligas/premier")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True and d["codigo"] == "E0" and d["nombre"] == "Premier League" and d["temporada"] == "2026/2027"
    assert [f["equipo"] for f in d["tabla"]] == ["B", "C", "A"]       # B 7 pts; C y A 4 pts, pero C tiene mejor diferencia (+2 contra +1)
    assert [f["posicion"] for f in d["tabla"]] == [1, 2, 3] and d["tabla"][0]["dg"] == 4
    assert d["partidos_jugados"] == 6 and d["partidos_pendientes"] == 4 and d["equipos_poca_historia"] == ["C"]


def test_si_la_liga_no_tiene_datos_dice_por_que_y_no_inventa_la_tabla(cliente, monkeypatch):
    monkeypatch.setattr(simulador_propio, "preparar", lambda codigo: {"ok": False, "razon": "La temporada 2026/2027 aún no tiene datos de los 20 equipos (12 vistos)."})
    d = cliente.get("/api/v1/ligas/laliga").json()
    assert d["ok"] is False and "tabla" not in d and "12 vistos" in d["razon"] and d["codigo"] == "SP1"


def test_una_liga_desconocida_es_404(cliente):
    assert cliente.get("/api/v1/ligas/no_existe").status_code == 404


def test_es_publico_no_pide_sesion(cliente, monkeypatch):
    monkeypatch.setattr(simulador_propio, "preparar", lambda codigo: _base())
    assert cliente.get("/api/v1/ligas/seriea").status_code == 200       # sin cabecera de autorización


def test_con_los_datos_reales_de_la_copia_cada_liga_responde_sin_romper(cliente):
    """Humo con la base real del repo si existe (omitido si no hay datos propios, p. ej. en la carpeta pública)."""
    try:
        disponibles = [x for x in simulador_propio.ligas_disponibles() if x["disponible"]]
    except Exception as exc:   # noqa: BLE001
        pytest.skip(f"sin datos propios en este entorno: {type(exc).__name__}")
    if not disponibles:
        pytest.skip("sin datos propios en este entorno")
    d = cliente.get(f"/api/v1/ligas/{disponibles[0]['slug']}").json()
    assert d["ok"] is True and len(d["tabla"]) >= 8 and d["tabla"][0]["pts"] >= d["tabla"][-1]["pts"]


def _p(local, visitante, gl, gv, dia, temporada, liga="E0"):
    return {"liga": liga, "temporada": temporada, "local": local, "visitante": visitante, "gl": gl, "gv": gv, "dia": dia}


def test_tabla_de_temporada_calcula_puntos_y_goles_a_mano():
    ps = [_p("A", "B", 2, 0, 1, "2024/2025"), _p("B", "A", 1, 1, 2, "2024/2025"), _p("A", "B", 9, 9, 3, "2023/2024")]   # el último es de otra temporada: no cuenta
    r = simulador_propio.tabla_de_temporada("E0", "2024/2025", ps)
    por = {f["equipo"]: f for f in r["tabla"]}
    assert por["A"] == {"equipo": "A", "pj": 2, "pts": 4, "gf": 3, "gc": 1} and por["B"] == {"equipo": "B", "pj": 2, "pts": 1, "gf": 1, "gc": 3}
    assert r["ok"] and r["partidos_jugados"] == 2 and r["completa"] is False
    assert simulador_propio.tabla_de_temporada("E0", "1999/2000", ps)["ok"] is False


def test_una_temporada_completa_se_reconoce_como_completa():
    eq = [f"E{i}" for i in range(8)]
    ps = [_p(a, b, 1, 0, i, "2024/2025") for i, (a, b) in enumerate((a, b) for a in eq for b in eq if a != b)]    # 8 equipos, ida y vuelta: 56 partidos
    assert simulador_propio.tabla_de_temporada("E0", "2024/2025", ps)["completa"] is True


def test_temporadas_de_liga_van_de_la_mas_reciente_a_la_mas_antigua_y_solo_de_esa_liga():
    ps = [_p("A", "B", 1, 0, 1, "2023/2024"), _p("A", "B", 1, 0, 2, "2025/2026"), _p("A", "B", 1, 0, 3, "2024/2025"), _p("X", "Y", 1, 0, 4, "2030/2031", liga="SP1")]
    assert simulador_propio.temporadas_de_liga("E0", ps) == ["2025/2026", "2024/2025", "2023/2024"]


def test_pedir_una_temporada_anterior_devuelve_su_tabla_y_la_lista_de_temporadas(cliente, monkeypatch):
    monkeypatch.setattr(simulador_propio, "tabla_de_temporada", lambda codigo, temporada, partidos=None: {"ok": True, "temporada": temporada, "completa": True, "partidos_jugados": 380, "datos_hasta": "2026-05-24",
        "tabla": [{"equipo": "A", "pj": 38, "pts": 80, "gf": 70, "gc": 30}, {"equipo": "B", "pj": 38, "pts": 85, "gf": 60, "gc": 30}]})
    d = cliente.get("/api/v1/ligas/premier", params={"temporada": "2025/2026"}).json()
    assert d["ok"] and d["temporada"] == "2025/2026" and d["completa"] is True and d["partidos_pendientes"] == 0
    assert [f["equipo"] for f in d["tabla"]] == ["B", "A"] and d["temporadas"] == ["2026/2027", "2025/2026"] and d["equipos_poca_historia"] == []


def test_pedir_la_temporada_actual_explicitamente_es_igual_que_no_pedir_ninguna(cliente, monkeypatch):
    monkeypatch.setattr(simulador_propio, "preparar", lambda codigo: _base())
    a = cliente.get("/api/v1/ligas/premier").json()
    b = cliente.get("/api/v1/ligas/premier", params={"temporada": "2026/2027"}).json()
    assert a == b and a["completa"] is False and a["partidos_pendientes"] == 4


def test_una_temporada_que_no_existe_es_404(cliente):
    assert cliente.get("/api/v1/ligas/premier", params={"temporada": "1999/2000"}).status_code == 404


def test_la_respuesta_actual_trae_las_temporadas_para_armar_el_selector(cliente, monkeypatch):
    monkeypatch.setattr(simulador_propio, "preparar", lambda codigo: _base())
    assert cliente.get("/api/v1/ligas/premier").json()["temporadas"] == ["2026/2027", "2025/2026"]
