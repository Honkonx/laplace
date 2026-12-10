"""`backend/scripts/inventario_campos_api.py`: aplana cargas de APIs, oculta ejemplos de campos secretos, no confunde `key` con un secreto y solo lee la base."""
from __future__ import annotations

import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "backend" / "scripts"))

import inventario_campos_api as inv  # noqa: E402


def _hojas(carga) -> dict:
    salida: dict = defaultdict(list)
    inv.aplanar(carga, "", salida)
    return salida


def test_las_listas_colapsan_sus_indices_y_se_cuentan_las_hojas():
    h = _hojas({"casas": [{"key": "a", "precio": 1.5}, {"key": "b", "precio": 2.0}], "id": 7})
    assert set(h) == {"casas[].key", "casas[].precio", "id"}
    assert h["casas[].precio"] == [1.5, 2.0]


def test_listas_y_diccionarios_vacios_se_registran_como_hoja():
    h = _hojas({"a": [], "b": {}})
    assert set(h) == {"a[]", "b"} and h["a[]"] == ["[]"] and h["b"] == ["{}"]


def test_un_campo_llamado_key_no_se_oculta_pero_un_token_si():
    assert inv.ejemplo_de("bookmakers[].key", ["bet365"]) == "bet365"
    assert inv.ejemplo_de("x_api_key", ["clave-real"]) == "(oculto)"
    assert inv.ejemplo_de("auth.token", ["abc"]) == "(oculto)"
    assert inv.ejemplo_de("equipo.nombre", [None, "", "Boca"]) == "Boca"


def test_el_tipo_resume_los_tipos_mas_frecuentes():
    assert inv.tipo_de([1, 2, None]) == "int/null"


def test_el_informe_marca_el_uso_segun_los_nombres_del_codigo():
    cargas = {"origen": [{"nombre": "x", "campo_sin_uso_zzz": 1}]}
    texto = inv.informe(cargas, {"nombre": 3})
    assert "| `origen` | 1 | 2 | 1 | 1 |" in texto
    assert "campo_sin_uso_zzz" in texto


def test_cargar_base_lee_en_solo_lectura_y_rotula_por_tipo(tmp_path):
    ruta = tmp_path / "t.db"
    con = sqlite3.connect(ruta)
    con.execute("create table stats_cache (cache_key text, tipo text, datos_json text)")
    con.execute("insert into stats_cache values ('k', 'odds', ?)", (json.dumps([{"home_team": "A"}]),))
    con.execute("insert into stats_cache values ('k2', 'odds', 'no es json')")
    con.commit()
    con.close()
    cargas = inv.cargar_base(ruta)
    assert list(cargas) == ["stats_cache:odds"] and len(cargas["stats_cache:odds"]) == 1
    con = sqlite3.connect(ruta)
    assert con.execute("select count(*) from stats_cache").fetchone()[0] == 2  # no se tocó nada


def test_cargar_muestras_rotula_por_nombre_de_archivo(tmp_path):
    (tmp_path / "apifootball_fixtures.json").write_text(json.dumps({"response": [{"fixture": {"id": 1}}]}), encoding="utf-8")
    (tmp_path / "roto.json").write_text("{", encoding="utf-8")
    cargas = inv.cargar_muestras(tmp_path)
    assert list(cargas) == ["muestra:apifootball_fixtures"]
