"""La tasa base de una ventana solo usa partidos jugados antes de ella (prueba metamórfica: añadir un resultado posterior no la cambia)."""
from __future__ import annotations

import pytest

from backend.api.models.partidos import ResultadoPartido
from backend.api.services import informe_semanal as inf


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    yield s
    s.close()


def _resultado(db, i, ganador, fecha):
    db.add(ResultadoPartido(fixture_id=f"F{i}", ganador=ganador, fecha_partido=fecha, actualizado_en="2026-12-01T00:00:00"))


def _llenar(db, desde=0, n=300, ganador="local", fecha="2026-10-01"):
    for i in range(desde, desde + n):
        _resultado(db, i, ganador, fecha)
    db.commit()


def test_un_resultado_posterior_no_cambia_la_tasa_base_de_la_ventana(db):
    _llenar(db, 0, 300, "local", "2026-10-01")
    antes = inf._tasa_base(db, antes_de="2026-11-01")
    _llenar(db, 1000, 400, "visitante", "2026-11-15")           # el futuro de esa ventana
    assert inf._tasa_base(db, antes_de="2026-11-01") == antes == (1.0, 0.0, 0.0)
    assert inf._tasa_base(db)[2] > 0.5                           # sin fecha de corte sí los cuenta


def test_sin_fecha_de_partido_no_se_puede_probar_que_fuera_anterior(db):
    _llenar(db, 0, 300, "local", "2026-10-01")
    for i in range(2000, 2400):
        _resultado(db, i, "empate", None)
    db.commit()
    assert inf._tasa_base(db, antes_de="2026-11-01") == (1.0, 0.0, 0.0)
