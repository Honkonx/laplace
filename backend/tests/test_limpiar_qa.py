"""`backend/scripts/limpiar_qa.py` borra solo las carpetas temporales de pytest y conserva las más recientes."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _cargar():
    spec = importlib.util.spec_from_file_location("limpiar_qa_prueba", RAIZ / "backend" / "scripts" / "limpiar_qa.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _crear(qa: Path, nombre: str, antiguedad: int) -> Path:
    carpeta = qa / nombre
    (carpeta / "popen-gw0").mkdir(parents=True)
    (carpeta / "popen-gw0" / "prueba.db").write_bytes(b"x")
    tiempo = 1_700_000_000 - antiguedad
    os.utime(carpeta, (tiempo, tiempo))
    return carpeta


def test_borra_las_antiguas_y_conserva_las_recientes_sin_tocar_lo_demas(tmp_path):
    modulo = _cargar()
    for i in range(5):
        _crear(tmp_path, f"bt_corrida{i}", antiguedad=i * 100)
    _crear(tmp_path, "pt_a", 0)
    otra = tmp_path / "maquina_del_tiempo"
    otra.mkdir()
    (otra / "repeticion.db").write_bytes(b"y")

    assert modulo.main(["--qa", str(tmp_path), "--conservar", "2"]) == 0          # informe: no borra
    assert len(list(tmp_path.glob("bt_*"))) == 5

    assert modulo.main(["--qa", str(tmp_path), "--conservar", "2", "--aplicar"]) == 0
    assert sorted(p.name for p in tmp_path.glob("bt_*")) == ["bt_corrida0", "bt_corrida1"]   # las 2 más recientes
    assert (tmp_path / "pt_a").exists()                                                       # una sola pt_: queda entre las conservadas
    assert (otra / "repeticion.db").exists()                                                  # lo ajeno no se toca


def test_una_carpeta_inexistente_no_falla_con_traza(tmp_path):
    assert _cargar().main(["--qa", str(tmp_path / "no_existe")]) == 1
