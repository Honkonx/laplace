"""The Odds API: el único sitio que gasta créditos reales respeta un tope diario TOTAL de peticiones (refresco y análisis del bot), ajustable en `core/cuotas.py`.
Hallazgo del ensayo del 2026-11-24: el análisis automático del bot gastó 148 créditos en ~10 minutos (de 464 a 316) porque solo el refresco tenía tope."""
from __future__ import annotations

import asyncio

import pytest

from backend.api.core import cuotas
from backend.api.db.cache import guardar_stats_cache
from backend.api.services import odds_fetch


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    yield s
    s.close()


@pytest.fixture()
def red(monkeypatch):
    """Cuenta las peticiones reales que se intentarían a The Odds API."""
    llamadas: list[str] = []

    class Respuesta:
        headers = {"x-requests-remaining": "300"}

        def raise_for_status(self):
            return None

        def json(self):
            return []

    async def falso(client, url, **kw):
        llamadas.append(url)
        return Respuesta()

    monkeypatch.setattr(odds_fetch, "get_con_reintento_429", falso)
    monkeypatch.setattr(cuotas, "_leer_ajustes", lambda: {})
    return llamadas


def _gastadas(db, n):
    guardar_stats_cache(db, odds_fetch._clave_consumo_odds(), "consumo", {"peticiones": n, "creditos": 2 * n, "restante_api": "300"}, ttl_horas_override=24)
    db.commit()


def _pedir(db):
    return asyncio.run(odds_fetch._pedir_eventos_the_odds_api(None, db, "soccer_italy_serie_a", None, ["k1"]))


def test_con_el_tope_alcanzado_no_se_hace_ninguna_peticion(db, red):
    _gastadas(db, cuotas.valor("odds_peticiones_dia"))
    assert _pedir(db) is None and red == []


def test_por_debajo_del_tope_si_se_consulta(db, red):
    _gastadas(db, cuotas.valor("odds_peticiones_dia") - 1)
    assert _pedir(db) == [] and len(red) == 1


def test_con_un_tope_ajustado_por_el_usuario_manda_el_ajuste(db, red, monkeypatch):
    monkeypatch.setattr(cuotas, "_leer_ajustes", lambda: {"odds_peticiones_dia": {"modo": "limite", "valor": 30}})
    _gastadas(db, 20)
    assert _pedir(db) == [] and len(red) == 1
    monkeypatch.setattr(cuotas, "_leer_ajustes", lambda: {"odds_peticiones_dia": {"modo": "limite", "valor": 5}})
    assert _pedir(db) is None and len(red) == 1


def test_sin_limite_deja_consultar_pero_la_reserva_de_fin_de_mes_sigue_protegiendo(db, red, monkeypatch):
    monkeypatch.setattr(cuotas, "_leer_ajustes", lambda: {"odds_peticiones_dia": {"modo": "sin_limite"}})
    _gastadas(db, 500)
    assert _pedir(db) == [] and len(red) == 1                                            # el tope diario ya no frena
    guardar_stats_cache(db, odds_fetch._clave_consumo_odds(), "consumo", {"peticiones": 500, "creditos": 1000, "restante_api": "5"}, ttl_horas_override=24)
    db.commit()
    assert _pedir(db) is None and len(red) == 1                                          # la reserva (créditos que quedan) sigue siendo un freno aparte


def test_el_tope_esta_en_el_registro_con_su_variable_y_su_defecto_conservador():
    t = cuotas.tope("odds_peticiones_dia")
    assert t.fuente == "the-odds-api" and t.periodo == "dia" and t.entorno == "LAPLACE_ODDS_MAX_DIA" and 1 <= t.defecto <= 12
