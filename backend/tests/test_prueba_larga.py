"""VIVO-2 (plan E): el script común de la prueba larga corre los mismos pasos en cualquier sistema, sobre una base de las MIGRACIONES REALES y con el exterior simulado en el límite HTTP."""
from __future__ import annotations

import http.server
import importlib.util
import json
import threading
from pathlib import Path

import pytest

from backend.api.models.predicciones import PronosticoExperimental
from backend.api.services import informe_semanal as inf
from backend.api.services import laboratorio_pronosticos as lab

RAIZ = Path(__file__).resolve().parents[2]
PASOS_ESPERADOS = ("doctor", "salud_backend", "salud_agente", "esquema_migraciones", "integridad_base", "claves_foraneas", "conteos", "modelo_artefactos", "cola_verificacion",
                   "pronosticos_duplicados", "instantes_utc", "cuota_gastada")


@pytest.fixture()
def pl(monkeypatch):
    spec = importlib.util.spec_from_file_location("prueba_larga_prueba", RAIZ / "backend" / "scripts" / "prueba_larga.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    # `doctor` lee el .env y los servicios de ESTA máquina: la suite no depende de lo que corra aquí
    monkeypatch.setitem(modulo.PASOS_FUNCIONES, "doctor", lambda ctx: ("ok", {"ok": 1}, "doctor simulado"))
    monkeypatch.setitem(modulo.PASOS_FUNCIONES, "modelo_artefactos", lambda ctx: ("aviso", {"estado": "aviso"}, "sin modelo (simulado)"))
    return modulo


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    lab.asegurar_experimentos_base(s)
    s.commit()
    try:
        yield s
    finally:
        s.close()


class _Salud(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        cuerpo = json.dumps({"status": "ok", "version": "prueba"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *args):  # sin ruido en la salida de la suite
        pass


@pytest.fixture()
def servidor():
    s = http.server.HTTPServer(("127.0.0.1", 0), _Salud)
    hilo = threading.Thread(target=s.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()
    s.server_close()


def _por_nombre(informe: dict) -> dict:
    return {p["nombre"]: p for p in informe["pasos"]}


def test_los_pasos_automaticos_son_exactamente_los_esperados(pl):
    """Si alguien quita (o agrega) un paso, esta prueba falla a propósito: las dos plataformas se comparan paso a paso."""
    assert pl.PASOS == PASOS_ESPERADOS
    assert set(pl.PASOS_FUNCIONES) == set(PASOS_ESPERADOS)


def test_el_recorrido_en_una_base_migrada_no_falla_y_dice_lo_que_midio(pl, db):
    informe = pl.ejecutar(db, sistema="prueba")
    pasos = _por_nombre(informe)
    assert tuple(pasos) == PASOS_ESPERADOS and informe["sistema"] == "prueba"
    for nombre in ("esquema_migraciones", "integridad_base", "claves_foraneas", "conteos", "cola_verificacion", "pronosticos_duplicados", "instantes_utc", "cuota_gastada"):
        assert pasos[nombre]["resultado"] == "ok", (nombre, pasos[nombre])
    assert pasos["salud_backend"]["resultado"] == "omitido" and pasos["salud_agente"]["resultado"] == "omitido"
    assert pasos["conteos"]["medida"]["tablas"] > 10 and "pronosticos_experimentales" in pasos["conteos"]["medida"]["por_tabla"]
    assert pasos["esquema_migraciones"]["medida"]["al_dia"] is True
    assert informe["resumen"]["falla"] == 0 and all(isinstance(p["duracion_s"], float) for p in informe["pasos"])


def test_un_instante_que_no_parece_fecha_y_hora_se_marca(pl, db):
    f = lab.registrar_pronostico(db, experimento_codigo="laplace_modelo", partido_id="p1", fecha_partido="2026-11-20", local="A", visitante="B", fuente="t", variante=inf.VARIANTE_PRINCIPAL,
                                 corte_datos_en="2026-11-19T00:00:00", hora_kickoff="2026-11-20T21:00:00", prob_local=0.5, prob_empate=0.3, prob_visitante=0.2)
    f.creado_en = "ayer por la tarde"
    db.commit()
    p = _por_nombre(pl.ejecutar(db, sistema="prueba"))["instantes_utc"]
    assert p["resultado"] == "aviso" and p["medida"]["con_formato_raro"] == 1 and db.query(PronosticoExperimental).count() == 1


def test_la_salud_contra_un_servidor_simulado_y_contra_uno_caido(pl, db, servidor):
    ok = _por_nombre(pl.ejecutar(db, url_backend=servidor, url_agente=servidor, sistema="prueba"))
    assert ok["salud_backend"]["resultado"] == "ok" and ok["salud_backend"]["medida"] == {"http": 200, "status": "ok", "version": "prueba"}
    caido = _por_nombre(pl.ejecutar(db, url_backend="http://127.0.0.1:9", url_agente=None, sistema="prueba"))
    assert caido["salud_backend"]["resultado"] == "falla" and caido["salud_agente"]["resultado"] == "omitido"


def test_un_paso_que_se_rompe_es_un_resultado_y_el_recorrido_sigue(pl, db, monkeypatch):
    def roto(ctx):
        raise RuntimeError("se cayó")

    monkeypatch.setitem(pl.PASOS_FUNCIONES, "integridad_base", roto)
    pasos = _por_nombre(pl.ejecutar(db, sistema="prueba"))
    assert pasos["integridad_base"]["resultado"] == "falla" and "RuntimeError" in pasos["integridad_base"]["detalle"]
    assert pasos["conteos"]["resultado"] == "ok"


def test_anotar_agrega_reemplaza_y_rechaza_pasos_desconocidos(pl, tmp_path):
    ruta = tmp_path / "prueba_larga_x.json"
    pl.anotar(ruta, "suite", "falla", "2 fallos", {"fallos": 2})
    d = pl.anotar(ruta, "suite", "ok", "4607 pasan", {"pasan": 4607})
    assert [p["nombre"] for p in d["pasos"]] == ["suite"] and d["pasos"][0]["resultado"] == "ok" and d["resumen"]["ok"] == 1 and d["resumen"]["falla"] == 0
    d = pl.anotar(ruta, "telegram", "omitido", "sin token")
    assert {p["nombre"] for p in d["pasos"]} == {"suite", "telegram"}
    with pytest.raises(ValueError):
        pl.anotar(ruta, "paso_inventado", "ok", "")
    with pytest.raises(ValueError):
        pl.anotar(ruta, "suite", "perfecto", "")


def test_la_medida_de_un_paso_manual_acepta_json_y_clave_valor_para_powershell(pl):
    """Hallado en la prueba larga: PowerShell se come las comillas del JSON de `--medida`; `clave=valor` sirve en cualquier shell."""
    assert pl.leer_medida('{"pasan": 4607, "fallos": 0}') == {"pasan": 4607, "fallos": 0}
    assert pl.leer_medida("pasan=4607,fallos=0,tasa=0.5,motor=rust") == {"pasan": 4607, "fallos": 0, "tasa": 0.5, "motor": "rust"}
    assert pl.leer_medida(None) is None and pl.leer_medida("") is None
