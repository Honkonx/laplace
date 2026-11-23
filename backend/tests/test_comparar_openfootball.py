"""MD-2: el comparador con la fuente abierta clasifica cada partido en su categoria (datos sinteticos, sin red)."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import comparar_openfootball as co  # noqa: E402


def _p(dia, local, visita, gl, gv):
    return {"fecha": date(2025, 9, dia), "local": local, "visitante": visita, "gl": gl, "gv": gv}


def _fila(abierta, propia):
    r = co.comparar({("E0", "2025/2026"): abierta}, {("E0", "2025/2026"): propia})
    return r["por_liga_y_temporada"][0], r["total"]


def test_mismo_partido_mismo_marcador_coincide():
    f, _ = _fila([_p(1, "Liverpool FC", "AFC Bournemouth", 4, 2)], [_p(1, "Liverpool", "Bournemouth", 4, 2)])
    assert (f["coinciden"], f["difieren_marcador"], f["sin_par_en_la_capa_propia"]) == (1, 0, 0)


def test_marcador_distinto_se_cuenta_como_diferencia():
    f, t = _fila([_p(1, "Liverpool FC", "AFC Bournemouth", 4, 2)], [_p(1, "Liverpool", "Bournemouth", 3, 2)])
    assert f["difieren_marcador"] == 1 and t["fraccion_que_difiere"] == 1.0


def test_la_zona_horaria_permite_un_dia_de_diferencia():
    f, _ = _fila([_p(2, "Arsenal FC", "Chelsea FC", 1, 0)], [_p(1, "Arsenal", "Chelsea", 1, 0)])
    assert f["coinciden"] == 1


def test_un_nombre_muy_distinto_con_el_mismo_marcador_es_variante_de_nombre_no_dato_distinto():
    f, _ = _fila([_p(3, "Borussia Mönchengladbach", "Bayer 04 Leverkusen", 2, 2)], [_p(3, "M'gladbach", "Leverkusen", 2, 2)])
    assert f["coinciden_con_nombre_distinto"] == 1 and f["sin_par_en_la_capa_propia"] == 0


def test_partido_que_no_existe_en_la_capa_propia_queda_sin_par_y_el_sobrante_propio_se_cuenta():
    f, _ = _fila([_p(4, "Everton FC", "Fulham FC", 0, 0)], [_p(4, "Sunderland", "Brentford", 1, 1)])
    assert f["sin_par_en_la_capa_propia"] == 1 and f["solo_en_la_capa_propia"] == 1
