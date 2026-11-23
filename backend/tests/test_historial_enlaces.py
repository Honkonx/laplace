"""UI-7: el historial web devuelve el id del partido (para enlazar a /partido/:id) solo de su dueño, sobre la base construida con las migraciones reales."""
from __future__ import annotations

import pytest

from backend.api.models.predicciones import HistorialPrediccionWeb
from backend.api.routers import web_catalog


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    yield s
    s.close()


def _fila(user, partido, local="Colo-Colo"):
    return HistorialPrediccionWeb(user_id=user, partido_id=partido, fecha="2026-11-18", liga="Chile", local=local, visitante="Huachipato", pick="local",
                                  confianza="MEDIA", resultado_json="{}", creado_en="2026-11-18T12:00:00")


def test_cada_item_trae_el_id_del_partido_y_el_historial_es_solo_del_dueno(db):
    db.add_all([_fila("u1", "P-100"), _fila("u1", "P-200", local="Cobreloa"), _fila("otra", "P-999")])
    db.commit()
    r = web_catalog.history(limit=30, offset=0, usuario={"sub": "u1"}, db=db)
    assert r["total"] == 2
    assert [i["match_id"] for i in r["items"]] == ["P-200", "P-100"]          # del mas nuevo al mas viejo
    assert all("id" in i and i["home"] and i["away"] for i in r["items"])
    assert "P-999" not in str(r)


def test_sin_historial_devuelve_lista_vacia(db):
    assert web_catalog.history(limit=30, offset=0, usuario={"sub": "nadie"}, db=db) == {"total": 0, "items": []}
