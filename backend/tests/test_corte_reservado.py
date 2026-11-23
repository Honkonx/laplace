"""MJ-7: el afinado no decide con el tramo reservado (desde 2025-07-01) y este se reporta aparte; el tramo de cada partido se calcula bien."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("numpy")
pytest.importorskip("scipy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import afinar_modelo_laplace as afinar  # noqa: E402
import evaluar_modelo_historico as emh  # noqa: E402

from backend.api.ml import datos  # noqa: E402


def test_los_cortes_estan_ordenados_y_el_reservado_es_posterior_al_de_prueba():
    assert afinar.CORTE_VALIDACION < afinar.CORTE_PRUEBA < datos.CORTE_RESERVADO
    assert emh.CORTE_DEV_TEST == afinar.CORTE_PRUEBA and emh.CORTE_RESERVADO == datos.CORTE_RESERVADO


@pytest.mark.parametrize("fecha,esperado", [(date(2023, 6, 30), "desarrollo"), (date(2023, 7, 1), "prueba"), (date(2025, 6, 30), "prueba"), (date(2025, 7, 1), "reservado"), (date(2026, 11, 1), "reservado")])
def test_el_tramo_de_cada_partido(fecha, esperado):
    assert emh.tramo(fecha.toordinal()) == esperado


def test_el_afinado_decide_sin_el_reservado_y_lo_reporta_aparte(monkeypatch, tmp_path):
    llamadas: list[tuple[int, int | None, dict]] = []

    def espia(por_liga, desde, hasta, hiper):
        llamadas.append((desde, hasta, hiper))
        mejor = hiper != afinar.ACTUAL                       # cualquier configuracion distinta de la actual «gana» en validacion
        return {"n": 10, "log_loss": 1.00 if mejor else 1.01, "rps": 0.2}

    monkeypatch.setattr(afinar, "medir", espia)
    monkeypatch.setattr(afinar.datos, "cargar_partidos", lambda: [])
    monkeypatch.setattr(afinar.datos, "agrupar_por_liga", lambda partidos: {})
    monkeypatch.setattr(afinar, "SALIDA", tmp_path / "afinacion.json")
    monkeypatch.setattr(sys, "argv", ["afinar", "--confirmar"])
    assert afinar.main() == 0

    # lo que decide (validacion y prueba) termina siempre antes de lo reservado
    for desde, hasta, _ in llamadas:
        if desde < datos.CORTE_RESERVADO:
            assert hasta is not None and hasta <= datos.CORTE_RESERVADO
    # lo unico que mira lo reservado es el bloque aparte, y empieza exactamente en el corte
    abiertas = [(d, h) for d, h, _ in llamadas if h is None]
    assert abiertas and all(d == datos.CORTE_RESERVADO for d, _ in abiertas)
    informe = (tmp_path / "afinacion.json").read_text(encoding="utf-8")
    assert "reservado_no_usado_para_decidir" in informe
