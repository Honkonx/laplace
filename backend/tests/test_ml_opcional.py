"""DEB-3: sin numpy, scipy o scikit-learn las pruebas del modelo se omiten con su motivo (antes daban 141 errores crípticos en un Debian sin --con-ml)."""
from __future__ import annotations

from types import SimpleNamespace

import conftest


def _item(nombre: str):
    marcas = []
    return SimpleNamespace(fspath=f"/algun/lado/{nombre}", add_marker=marcas.append, marcas=marcas)


def test_sin_numpy_se_omiten_solo_los_archivos_que_lo_necesitan(monkeypatch):
    monkeypatch.setattr(conftest, "_falta_ml", lambda: ["numpy", "scipy"])
    del_modelo, de_otra_cosa = _item("test_ml_laplace.py"), _item("test_auth.py")
    conftest.pytest_collection_modifyitems(None, [del_modelo, de_otra_cosa])
    assert len(del_modelo.marcas) == 1 and de_otra_cosa.marcas == []
    razon = del_modelo.marcas[0].kwargs["reason"]
    assert "numpy, scipy" in razon and "./instalar.sh --con-ml" in razon


def test_con_las_dependencias_no_se_omite_nada(monkeypatch):
    monkeypatch.setattr(conftest, "_falta_ml", lambda: [])
    item = _item("test_ml_laplace.py")
    conftest.pytest_collection_modifyitems(None, [item])
    assert item.marcas == []


def test_la_lista_nombra_solo_archivos_que_existen():
    from pathlib import Path

    carpeta = Path(conftest.__file__).parent
    assert [n for n in conftest.ARCHIVOS_QUE_NECESITAN_ML if not (carpeta / n).is_file()] == []
