"""Los mejor evaluados primero (AUT-4): se ordena, nunca se excluye; una muestra chica pesa poco; el histórico suficiente manda sobre el vivo; sin datos todo queda como estaba."""
from __future__ import annotations

import math

from backend.api.services import prioridad_evidencia as pe

BUENA = {"liga": "Premier League", "n": 400, "log_loss": 0.95}
MALA = {"liga": "Liga X", "n": 300, "log_loss": 1.12}          # peor que repartir por igual (ln 3 = 1,0986)
CHICA = {"liga": "Liga Nueva", "n": 5, "log_loss": 0.50}        # muy buena, pero con 5 partidos no se sabe


def test_el_puntaje_es_la_ventaja_sobre_el_azar_encogida_por_el_tamano_de_la_muestra():
    assert math.isclose(pe.puntaje(30, 0.9986), (math.log(3) - 0.9986) * 30 / 60, rel_tol=1e-9)
    assert pe.puntaje(300, 0.95) > pe.puntaje(10, 0.95) > 0
    assert pe.puntaje(300, 1.12) < 0


def test_tres_grupos_en_orden_buena_sin_evidencia_y_sin_ventaja():
    r = pe.ranking_desde(None, [BUENA, MALA, CHICA])
    assert r["premierleague"]["grupo"] == pe.GRUPO_BUENAS
    assert r["ligax"]["grupo"] == pe.GRUPO_SIN_VENTAJA
    assert r["liganueva"]["grupo"] == pe.GRUPO_SIN_EVIDENCIA          # 5 casos: no alcanza para decidir, por buena que parezca


def test_ordenar_pone_primero_a_las_mejores_y_no_excluye_a_ninguna():
    r = pe.ranking_desde(None, [BUENA, MALA, CHICA])
    partidos = [("a", "Liga X"), ("b", "Liga Desconocida"), ("c", "Premier League"), ("d", "Liga Nueva"), ("e", "Premier League")]
    orden = pe.ordenar(partidos, r, lambda p: p[1])
    assert [p[0] for p in orden] == ["c", "e", "d", "b", "a"]                 # buenas (estable); sin evidencia (la de 5 casos buenos antes que la totalmente desconocida); al final la que no gana al azar
    assert len(orden) == len(partidos)


def test_los_nombres_se_cruzan_sin_mayusculas_ni_tildes():
    r = pe.ranking_desde(None, [{"liga": "Süper Lig", "n": 100, "log_loss": 0.95}])
    assert pe.clave_de_orden("SUPER LIG", r)[0] == pe.GRUPO_BUENAS


def test_el_historico_suficiente_manda_sobre_el_vivo():
    vivo = [{"liga": "Serie A", "n": 40, "log_loss": 1.20}]
    historico = [{"liga": "Serie A", "n": 2000, "log_loss": 0.98}]
    r = pe.ranking_desde(historico, vivo)
    assert r["seriea"]["origen"] == "histórico" and r["seriea"]["grupo"] == pe.GRUPO_BUENAS


def test_el_vivo_suficiente_se_usa_si_el_historico_es_chico():
    r = pe.ranking_desde([{"liga": "Serie A", "n": 10, "log_loss": 0.5}], [{"liga": "Serie A", "n": 60, "log_loss": 0.97}])
    assert r["seriea"]["origen"] == "en vivo"


def test_sin_ranking_el_orden_original_se_conserva():
    partidos = [("a", "X"), ("b", "Y"), ("c", "Z")]
    assert pe.ordenar(partidos, {}, lambda p: p[1]) == partidos


def test_entradas_rotas_se_ignoran():
    r = pe.ranking_desde([{"liga": "A"}, {"liga": None, "n": 50, "log_loss": 1.0}, {"liga": "B", "n": "x", "log_loss": 1.0}], [{"liga": "C", "n": 100, "log_loss": 0.9}])
    assert list(r) == ["c"]


def test_el_ranking_sin_base_o_sin_datos_no_falla():
    class BaseRota:
        def query(self, *a, **k):
            raise RuntimeError("sin tabla")

    assert pe.ranking(BaseRota()) == {}
