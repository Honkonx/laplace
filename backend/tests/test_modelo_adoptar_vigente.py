"""D-7 (prueba larga en Windows, 2026-11-20): en una base nueva con el modelo copiado a disco, `ml_modelos` estaba vacía: las predicciones del modelo quedaban con un modelo_id huérfano y los trabajos del modelo
(`registro.modelo_vigente`) no tenían modelo con que trabajar. `adoptar_vigente_del_puntero` registra el modelo del puntero con su mismo id, una sola vez."""
from __future__ import annotations

import hashlib
import json

import pytest
from sqlalchemy import select

from backend.api.ml.laplace import registro
from backend.api.models.ml_modelo import MlModelo

ARTEFACTO = {"familia": "prueba", "valor": 7}


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture()
def puntero(tmp_path, monkeypatch):
    monkeypatch.setattr(registro, "RUTA_ARTEFACTOS", tmp_path)
    registro._cache_puntero.clear()
    texto = json.dumps(ARTEFACTO)
    (tmp_path / "laplace-prueba-v1.json").write_text(texto, encoding="utf-8")
    sha = hashlib.sha256(texto.encode()).hexdigest()
    (tmp_path / registro.PUNTERO).write_text(json.dumps({"id": 5, "nombre": "laplace-prueba", "version": "v1", "estado": "activo", "ruta": "E:\\otra\\laplace-prueba-v1.json", "sha256": sha}), encoding="utf-8")
    yield sha
    registro._cache_puntero.clear()


def test_una_base_nueva_adopta_el_modelo_del_puntero_con_su_mismo_id(db, puntero):
    assert registro.modelo_vigente(db) is None  # el defecto: sin modelo registrado
    r = registro.adoptar_vigente_del_puntero(db)
    assert r == {"estado": "adoptado", "id": 5}
    activo = registro.modelo_vigente(db)
    assert activo.id == 5 and activo.nombre == "laplace-prueba" and activo.estado == "activo" and activo.artefacto_sha256 == puntero
    assert registro.cargar_artefacto(activo) == ARTEFACTO  # y su artefacto se encuentra por nombre aunque la ruta sea de otra máquina


def test_adoptar_dos_veces_no_duplica(db, puntero):
    registro.adoptar_vigente_del_puntero(db)
    assert registro.adoptar_vigente_del_puntero(db) == {"estado": "ya_estaba", "id": 5}
    assert len(db.scalars(select(MlModelo)).all()) == 1


def test_si_la_base_ya_tiene_ese_nombre_y_version_con_otro_id_no_se_toca(db, puntero):
    db.add(MlModelo(id=9, nombre="laplace-prueba", version="v1", familia="prueba", tarea="1x2", estado="sombra", creado_en="2026-11-20T00:00:00"))
    db.commit()
    assert registro.adoptar_vigente_del_puntero(db) == {"estado": "ya_estaba", "id": 9}
    assert db.get(MlModelo, 9).estado == "sombra"  # no se promueve ni se pisa lo que la base ya decidió


def test_sin_puntero_o_con_huella_distinta_no_adopta_nada(db, tmp_path, monkeypatch):
    monkeypatch.setattr(registro, "RUTA_ARTEFACTOS", tmp_path)
    registro._cache_puntero.clear()
    assert registro.adoptar_vigente_del_puntero(db) == {"estado": "sin_puntero", "id": None}
    (tmp_path / "laplace-prueba-v1.json").write_text(json.dumps(ARTEFACTO), encoding="utf-8")
    (tmp_path / registro.PUNTERO).write_text(json.dumps({"id": 5, "nombre": "x", "version": "v1", "estado": "activo", "ruta": "laplace-prueba-v1.json", "sha256": "0" * 64}), encoding="utf-8")
    registro._cache_puntero.clear()
    assert registro.adoptar_vigente_del_puntero(db) == {"estado": "sin_puntero", "id": None}
    assert db.scalars(select(MlModelo)).all() == []
    registro._cache_puntero.clear()


def test_el_doctor_dice_como_arreglar_las_predicciones_sin_modelo_registrado():
    from backend.scripts import auditar_integridad

    texto = auditar_integridad.resumen([{"relacion": "ml_predicciones.modelo_id → ml_modelos.id", "con_valor": 12, "huerfanos": 12, "porcentaje": 100.0, "informativa": False}])
    assert "modelo_laplace.py adoptar" in texto
    assert "adoptar" not in auditar_integridad.resumen([{"relacion": "otra.col → otra.id", "con_valor": 3, "huerfanos": 1, "porcentaje": 33.3, "informativa": False}])
