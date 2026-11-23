"""MD-3: la regresion del Elo entre temporadas es un hiperparametro del estado; sin la clave no cambia nada y con ella encoge exactamente hacia 1500."""
from __future__ import annotations

import pytest

from backend.api.ml.laplace import entrenamiento as ent


def _partido(dia, temporada, local, visita, gl, gv):
    return {"dia": dia, "temporada": temporada, "local": local, "visitante": visita, "gl": gl, "gv": gv, "resultado": "H" if gl > gv else ("A" if gl < gv else "D")}


PARTIDOS = [
    _partido(1, "2024/2025", "A", "B", 3, 0), _partido(8, "2024/2025", "B", "A", 0, 2), _partido(15, "2024/2025", "A", "B", 2, 1),
    _partido(400, "2025/2026", "A", "B", 1, 1),                  # primer partido de la temporada nueva
]


def test_sin_la_clave_el_recorrido_es_identico_al_de_siempre():
    a, ea = ent.recorrer(PARTIDOS)
    b, eb = ent.recorrer(PARTIDOS, {"regresion": 0.0})
    assert a == b and ea.elo == eb.elo


def test_con_regresion_el_elo_se_encoge_exactamente_hacia_1500_al_cambiar_de_temporada():
    # Elo al final de la temporada 1, calculado con el mismo estado y sin regresion (oraculo: se detiene antes del partido nuevo)
    _, antes = ent.recorrer(PARTIDOS[:3])
    elo_a, elo_b = antes.elo["A"], antes.elo["B"]
    assert abs(elo_a - 1500.0) > 1.0                               # hay algo que encoger
    r = 0.4
    filas, _ = ent.recorrer(PARTIDOS, {"regresion": r})
    sin, _ = ent.recorrer(PARTIDOS)
    esperado = (elo_a + ent.VENTAJA_ELO - elo_b)                   # diferencia de Elo SIN regresion, con la ventaja de local
    encogido = (1500.0 + (1 - r) * (elo_a - 1500.0)) + ent.VENTAJA_ELO - (1500.0 + (1 - r) * (elo_b - 1500.0))
    i = ent.NOMBRES_FEATURES.index("dif_elo")
    assert sin[3][0][i] == pytest.approx(esperado / 400.0)
    assert filas[3][0][i] == pytest.approx(encogido / 400.0)
    assert filas[:3] == sin[:3]                                    # dentro de la temporada no cambia nada


def test_la_regresion_total_deja_a_todos_en_1500_al_empezar_la_temporada():
    filas, _ = ent.recorrer(PARTIDOS, {"regresion": 1.0})
    assert filas[3][0][ent.NOMBRES_FEATURES.index("dif_elo")] == pytest.approx(ent.VENTAJA_ELO / 400.0)
