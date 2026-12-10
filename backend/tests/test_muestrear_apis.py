"""`backend/scripts/muestrear_apis.py` con respuestas simuladas: tope por fuente, ids encadenados, la clave nunca se guarda ni se imprime, una fuente caída no detiene a las demás."""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "backend" / "scripts"))

import muestrear_apis as m  # noqa: E402

CLAVE = "clave-secreta-de-prueba-123"


def _falso(visto: list, respuestas: dict | None = None, falla_en: str = ""):
    def abrir(req):
        visto.append(req)
        if falla_en and falla_en in req.full_url:
            raise OSError("sin red")
        for patron, cuerpo in (respuestas or {}).items():
            if patron in req.full_url:
                return 200, {"x-ratelimit-requests-remaining": "88"}, json.dumps(cuerpo).encode()
        return 200, {}, b'{"ok": true}'

    return abrir


def _solo(fuente: str):
    return [p for p in m.PETICIONES if p.fuente == fuente]


def test_el_tope_por_fuente_corta_las_peticiones(tmp_path):
    visto: list = []
    informe = m.muestrear(_solo("bsd"), {"bsd": CLAVE}, tmp_path, {"bsd": 2}, abrir=_falso(visto, {"events/?limit": {"results": [{"id": 9}]}}), dormir=lambda _s: None)
    assert len(visto) == 2 and len(informe.hechas) == 2
    assert all(motivo == "tope de la fuente" for _f, _i, motivo in informe.saltadas)


def test_un_id_sacado_de_una_respuesta_se_usa_en_las_peticiones_siguientes(tmp_path):
    visto: list = []
    m.muestrear(_solo("api-football"), {"api-football": CLAVE}, tmp_path, {"api-football": 12},
                abrir=_falso(visto, {"/fixtures?date": {"response": [{"fixture": {"id": 4242}}]}}), dormir=lambda _s: None)
    assert any("fixture=4242" in r.full_url for r in visto)
    assert any(r.full_url.endswith("fixtures?id=4242") for r in visto)


def test_si_la_respuesta_no_trae_el_id_se_saltan_las_dependientes_sin_gastar(tmp_path):
    visto: list = []
    informe = m.muestrear(_solo("api-football"), {"api-football": CLAVE}, tmp_path, {"api-football": 12}, abrir=_falso(visto, {"/fixtures?date": {"response": []}}), dormir=lambda _s: None)
    assert not any("fixture=" in r.full_url for r in visto)
    assert any("falta fixture" in motivo for _f, _i, motivo in informe.saltadas)


def test_la_clave_no_se_guarda_ni_se_anota_en_ninguna_muestra(tmp_path):
    visto: list = []
    informe = m.muestrear(_solo("the-odds-api"), {"the-odds-api": CLAVE}, tmp_path, {"the-odds-api": 3}, abrir=_falso(visto), dormir=lambda _s: None)
    assert any(CLAVE in r.full_url for r in visto)   # sí viaja en la petición (así lo pide el proveedor)
    for archivo in tmp_path.iterdir():
        assert CLAVE not in archivo.read_text(encoding="utf-8")
    assert all(CLAVE not in url for _f, _i, url, _e in informe.hechas)


def test_sin_clave_no_se_llama_a_la_fuente(tmp_path):
    visto: list = []
    informe = m.muestrear(_solo("livescore6"), {}, tmp_path, {"livescore6": 1}, abrir=_falso(visto), dormir=lambda _s: None)
    assert visto == [] and informe.saltadas[0][2].startswith("sin clave")


def test_una_fuente_caida_no_detiene_a_las_demas_y_el_error_no_lleva_la_clave(tmp_path):
    visto: list = []
    peticiones = _solo("bsd")[:1] + _solo("football-data.co.uk")[:1]
    informe = m.muestrear(peticiones, {"bsd": CLAVE}, tmp_path, {"bsd": 1, "football-data.co.uk": 1}, abrir=_falso(visto, falla_en="bzzoiro"), dormir=lambda _s: None)
    assert [f for f, _i, _m in informe.fallidas] == ["bsd"] and len(informe.hechas) == 1
    assert CLAVE not in " ".join(motivo for _f, _i, motivo in informe.fallidas)


def test_simular_no_llama_a_nadie(tmp_path):
    visto: list = []
    informe = m.muestrear(_solo("bsd"), {"bsd": CLAVE}, tmp_path, {"bsd": 3}, abrir=_falso(visto), dormir=lambda _s: None, simular=True)
    assert visto == [] and len(informe.hechas) == 3 and all(e == "simulada" for *_x, e in informe.hechas)


def test_la_respuesta_cruda_y_la_cuota_quedan_guardadas(tmp_path):
    m.muestrear(_solo("football-data.co.uk")[:1], {}, tmp_path, {"football-data.co.uk": 1}, abrir=lambda _r: (200, {"X-RequestsAvailable": "7"}, b"Div,Date\nE0,17/08/24\n"), dormir=lambda _s: None)
    assert (tmp_path / "football-data.co.uk__csv_liga.txt").read_text(encoding="utf-8").startswith("Div,Date")
    meta = json.loads((tmp_path / "football-data.co.uk__csv_liga.meta.json").read_text(encoding="utf-8"))
    assert meta["estado"] == 200 and meta["cuota"] == {"X-RequestsAvailable": "7"}


def test_los_topes_por_defecto_estan_dentro_de_la_cuota_gratuita():
    assert m.TOPES["api-football"] <= 15 and m.TOPES["livescore6"] == 1 and m.TOPES["the-odds-api"] <= 3
    assert {p.fuente for p in m.PETICIONES} == set(m.TOPES)


def test_una_respuesta_que_devuelve_la_clave_y_el_correo_no_los_guarda():
    """OddsPapi `/account` devuelve `api_key` y `email` en el cuerpo: la muestra no puede conservarlos (hallazgo del 2026-12-09)."""
    cuerpo = b'{"api_key": "SECRETA-123", "email": "alguien@ejemplo.com", "plan": "free", "x": "SECRETA-123"}'
    limpio = m.redactar_cuerpo(cuerpo, "SECRETA-123")
    assert b"SECRETA-123" not in limpio and b"ejemplo.com" not in limpio and b'"plan": "free"' in limpio
    assert json.loads(limpio)["email"] == "<redactado>"   # sigue siendo JSON válido y conserva el nombre del campo
