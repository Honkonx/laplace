"""Los goles se califican con la probabilidad de «más de 2,5» (log loss) y el error del total, no con el marcador exacto (día de prueba 2026-11-23:
el marcador probable fue «1-1» en 10 de 11 partidos, así que no distinguía nada). Sale de los mismos goles esperados, sin columnas nuevas."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from backend.api.services import calificacion_goles as cg
from backend.api.services import laboratorio_pronosticos as lab


def _a_mano(lam_total: float) -> float:
    """Oráculo independiente: 1 menos la suma explícita de P(0), P(1) y P(2) de una Poisson."""
    return 1 - sum(math.exp(-lam_total) * lam_total ** k / math.factorial(k) for k in range(3))


@pytest.mark.parametrize("local, visitante", [(1.5, 1.5), (0.9, 1.1), (2.6, 1.3), (0.4, 0.3)])
def test_la_probabilidad_de_mas_de_2_5_coincide_con_la_suma_explicita(local, visitante):
    assert cg.prob_mas_de_2_5(local, visitante) == pytest.approx(_a_mano(local + visitante), abs=1e-12)


def test_un_total_esperado_de_3_da_0_5768():
    assert cg.prob_mas_de_2_5(1.5, 1.5) == pytest.approx(0.57681, abs=1e-5)


@pytest.mark.parametrize("local, visitante", [(None, 1.0), (1.0, None), (-0.1, 1.0), (0.0, 0.0)])
def test_sin_goles_esperados_validos_no_se_inventa_una_probabilidad(local, visitante):
    assert cg.prob_mas_de_2_5(local, visitante) is None


def _fila(esp_l, esp_v, real_l, real_v):
    return SimpleNamespace(goles_local_esperados=esp_l, goles_visitante_esperados=esp_v, goles_local_real=real_l, goles_visitante_real=real_v)


def test_el_resumen_mide_log_loss_acierto_error_y_sesgo_contra_la_tasa_base():
    filas = [_fila(1.5, 1.5, 3, 1), _fila(1.0, 1.0, 0, 1), _fila(1.8, 1.2, 2, 3), _fila(None, None, 1, 0)]   # la última no tiene goles esperados: no cuenta
    r = cg.resumen_goles(filas)
    assert r["n"] == 3
    p = [_a_mano(3.0), _a_mano(2.0), _a_mano(3.0)]
    real = [1, 0, 1]
    esperado_ll = sum(-math.log(pi if y else 1 - pi) for pi, y in zip(p, real)) / 3
    assert r["log_loss_mas_2_5"] == pytest.approx(esperado_ll, abs=1e-4)
    assert r["acierto_mas_2_5"] == 3                                  # 0,577 > 0,5 con 4 goles; 0,323 < 0,5 con 1 gol; 0,577 con 5 goles
    assert r["error_medio_total"] == pytest.approx((1 + 1 + 2) / 3, abs=1e-4)      # |3-4|, |2-1|, |3-5|
    assert r["sesgo_total"] == pytest.approx(((3 - 4) + (2 - 1) + (3 - 5)) / 3, abs=1e-4)
    assert r["tasa_base_mas_2_5"] == pytest.approx(2 / 3, abs=1e-4)
    base_ll = -(2 * math.log(2 / 3) + math.log(1 / 3)) / 3
    assert r["log_loss_tasa_base"] == pytest.approx(base_ll, abs=1e-4)


def test_sin_filas_con_resultado_el_resumen_es_none():
    assert cg.resumen_goles([]) is None
    assert cg.resumen_goles([_fila(1.0, 1.0, None, None)]) is None


def test_el_reporte_del_laboratorio_incluye_los_goles_de_cada_comparador(db_session):
    lab.asegurar_experimentos_base(db_session)
    for pid, esp, real in (("G1", (1.5, 1.5), (3, 1)), ("G2", (1.0, 1.0), (0, 1))):
        lab.registrar_pronostico(db_session, experimento_codigo="dixon_coles_historico", partido_id=pid, fecha_partido="2999-01-01", local="A", visitante="B", liga="Liga",
                                 fuente="laplace", variante="dixon_coles_historico", corte_datos_en="2026-11-01T00:00:00", hora_kickoff="2999-01-01T20:00:00",
                                 pick="local", prob_local=0.5, prob_empate=0.3, prob_visitante=0.2, goles_local_esperados=esp[0], goles_visitante_esperados=esp[1])
        lab.evaluar_partido(db_session, partido_id=pid, goles_local=real[0], goles_visitante=real[1])
    db_session.commit()
    comp = next(c for c in lab.reporte_laboratorio(db_session)["comparadores"] if c["experimento"] == "dixon_coles_historico")
    assert comp["goles"]["n"] == 2 and "log_loss_mas_2_5" in comp["goles"] and "marcador_exacto" not in comp["goles"]
