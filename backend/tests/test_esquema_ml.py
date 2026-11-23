"""MD-18: el contrato de POST /api/v1/ml/predict (ml-1) esta fijado por esquemas JSON versionados; si la entrada o la salida cambian sin tocar el esquema, esta prueba falla."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")
pytest.importorskip("numpy")
pytest.importorskip("hypothesis")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generar_esquemas_ml as gen  # noqa: E402
from test_ml_robustez import RUTA, _sin_limite_de_ritmo, artefacto, cliente, cliente_con_modelo, db  # noqa: E402, F401

from backend.api.routers.ml_modelo import VERSION_CONTRATO  # noqa: E402

ESQUEMAS = Path(gen.CARPETA)


def _salida() -> dict:
    return json.loads((ESQUEMAS / "ml_predict_salida.schema.json").read_text(encoding="utf-8"))


def _valida(esquema: dict, objeto: dict) -> bool:
    return jsonschema.Draft202012Validator(esquema).is_valid(objeto)


def test_los_dos_esquemas_son_validos_y_declaran_la_version_del_contrato():
    jsonschema.Draft202012Validator.check_schema(gen.esquema_de_entrada())
    jsonschema.Draft202012Validator.check_schema(_salida())
    assert _salida()["$id"].endswith(VERSION_CONTRATO) and gen.esquema_de_entrada()["$id"].endswith(VERSION_CONTRATO)


def test_el_esquema_de_entrada_versionado_es_el_que_sale_del_codigo():
    escrito = json.loads((ESQUEMAS / "ml_predict_entrada.schema.json").read_text(encoding="utf-8"))
    assert escrito == json.loads(json.dumps(gen.esquema_de_entrada(), sort_keys=True)), "cambio la entrada: python backend/scripts/generar_esquemas_ml.py"


def test_una_respuesta_real_con_modelo_cumple_el_esquema_de_salida(cliente_con_modelo, artefacto):
    r = cliente_con_modelo.post(RUTA, json={"local": artefacto["local"], "visitante": artefacto["visitante"], "liga": "AAA"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert _valida(_salida(), r.json()), r.json()


def test_una_respuesta_real_sin_modelo_cumple_el_esquema_de_salida(cliente):
    r = cliente.post(RUTA, json={"local": "Zzz", "visitante": "Yyy"})
    assert r.status_code == 200 and r.json()["ok"] is False
    assert _valida(_salida(), r.json()), r.json()


def test_una_entrada_invalida_se_rechaza_con_422_y_la_que_cumple_el_esquema_se_acepta(cliente):
    entrada = gen.esquema_de_entrada()
    assert not _valida(entrada, {"local": "A"})                                  # falta el visitante
    assert cliente.post(RUTA, json={"local": "A"}).status_code == 422
    assert _valida(entrada, {"local": "A", "visitante": "B"})
    assert cliente.post(RUTA, json={"local": "A", "visitante": "B"}).status_code == 200


def test_contraprueba_el_esquema_detecta_una_clave_nueva_y_una_que_falta(cliente_con_modelo, artefacto):
    ok = cliente_con_modelo.post(RUTA, json={"local": artefacto["local"], "visitante": artefacto["visitante"], "liga": "AAA"}).json()
    con_extra = {**ok, "campo_nuevo_sin_documentar": 1}
    sin_p1x2 = {k: v for k, v in ok.items() if k != "p1x2"}
    contrato_roto = copy.deepcopy(ok) | {"contrato": "ml-2"}
    for malo in (con_extra, sin_p1x2, contrato_roto):
        assert not _valida(_salida(), malo)
