"""Los nombres que escribe el scoreboard público de ESPN llegan al modelo propio (plan F, `PASADO-10`).

Medido el 2026-11-21 con el calendario real de ESPN (7 ligas, 54 partidos): 51 tenían pronóstico propio y 3 caían al respaldo porque «Deportivo», «Feyenoord Rotterdam» y «Ajax Amsterdam»
no estaban en los alias de nombres en vivo, aunque los tres equipos sí tienen historia en los datos. La prueba usa los datos y los alias locales, que no se publican: se omite sin ellos."""
from __future__ import annotations

from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
HAY_ALIAS = (RAIZ / "backend" / "api" / "ml" / "alias" / "equipos_alias_vivo.json").is_file() and (RAIZ / "backend" / "api" / "ml" / "artefactos" / "dixon_coles_ligas.json").is_file()


@pytest.mark.skipif(not HAY_ALIAS, reason="los alias vivos y el histórico no se publican")
@pytest.mark.parametrize("local,visitante,liga,pais,codigo", [
    ("Alavés", "Deportivo", "La Liga", "Spain", "SP1"),
    ("Feyenoord Rotterdam", "Excelsior", "Eredivisie", "Netherlands", "N1"),
    ("Ajax Amsterdam", "ADO Den Haag", "Eredivisie", "Netherlands", "N1"),
])
def test_los_nombres_de_espn_se_resuelven_a_la_liga_y_los_equipos_del_modelo(local, visitante, liga, pais, codigo, monkeypatch):
    from backend.api.services import modelo_historico

    # El `conftest` aísla los artefactos para que ninguna prueba dependa de la máquina; esta mide justamente los datos locales, así que repone las rutas reales.
    monkeypatch.setattr(modelo_historico, "DIR_ARTEFACTOS", RAIZ / "backend" / "api" / "ml" / "artefactos")
    modelo_historico._artefactos.cache_clear()
    modelo_historico._tasas_por_liga.cache_clear()
    r = modelo_historico._resolver({"local": local, "visitante": visitante, "liga": liga, "pais": pais})  # noqa: SLF001
    assert r and r[0] == codigo, f"{local} - {visitante} no resuelve en {codigo}"
