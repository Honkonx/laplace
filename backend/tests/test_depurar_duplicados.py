import sqlite3

from backend.scripts import depurar_pronosticos_duplicados as dep


def _base(tmp_path):
    ruta = str(tmp_path / "b.db")
    c = sqlite3.connect(ruta)
    c.execute("CREATE TABLE pronosticos_experimentales (id INTEGER PRIMARY KEY, partido_id TEXT, variante TEXT, resultado_real TEXT)")
    c.executemany("INSERT INTO pronosticos_experimentales (partido_id, variante, resultado_real) VALUES (?,?,?)",
                  [("p", "v", None), ("p", "v", None), ("p", "v", "H"), ("q", "v", None)])
    c.commit()
    c.close()
    return ruta


def test_informa_sin_escribir_y_luego_borra_solo_el_duplicado_pendiente(tmp_path):
    ruta = _base(tmp_path)
    assert dep.depurar(ruta, aplicar=False) == 1
    assert sqlite3.connect(ruta).execute("select count(*) from pronosticos_experimentales").fetchone()[0] == 4
    assert dep.depurar(ruta, aplicar=True) == 1
    assert sqlite3.connect(ruta).execute("select count(*) from pronosticos_experimentales").fetchone()[0] == 3
    assert dep.depurar(ruta, aplicar=True) == 0          # idempotente
