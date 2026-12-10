"""Las fechas de partido se guardan siempre como AAAA-MM-DD (plan docs/mejoras/backend/02_PLAN_FECHAS_E2E_Y_CARGA_PEREZOSA, FE-1).

Defecto medido: 70 filas de la base real tenían AAAAMMDD y un filtro por texto las dejaba fuera en silencio. Tres capas: los escritores normalizan, la migración convierte lo viejo
sobre la base construida con las migraciones reales, y la consulta que se rompía (`acierto_por_liga.por_dia`) cuenta esas filas."""
from __future__ import annotations

import json

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from backend.api.core.config import settings
from backend.api.db import jobs_repo
from backend.api.models.predicciones import HistorialPrediccionWeb, PrediccionVarianteAgente
from backend.api.services import informe_semanal as inf
from backend.api.services import laboratorio_pronosticos as lab
from backend.api.services.fechas_bd import FechaBdInvalida, fecha_bd_o_none, normalizar_fecha_bd

REVISION_ANTERIOR = "a3c5e7f9b1d4"


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    try:
        yield s
    finally:
        s.close()


def _laboratorio(db, fecha):
    return lab.registrar_pronostico(db, experimento_codigo="laplace_modelo", partido_id=f"p-{fecha}", fecha_partido=fecha, local="A", visitante="B", fuente="t", variante=inf.VARIANTE_PRINCIPAL,
                                    corte_datos_en="2026-10-28T00:00:00", hora_kickoff="2026-10-29T21:00:00", liga="Chile", prob_local=0.5, prob_empate=0.3, prob_visitante=0.2)


# ---------------------------------------------------------------- los escritores
def test_el_laboratorio_guarda_aaaa_mm_dd_aunque_llegue_aaaammdd(db):
    assert _laboratorio(db, "20261029").fecha_partido == "2026-10-29"
    assert _laboratorio(db, "2026-10-30").fecha_partido == "2026-10-30"


def test_el_laboratorio_rechaza_una_fecha_que_no_existe_en_vez_de_guardarla(db):
    with pytest.raises(FechaBdInvalida):
        _laboratorio(db, "20261340")
    with pytest.raises(ValueError):
        _laboratorio(db, "2026--0-9-")


def test_los_tres_creadores_de_trabajos_guardan_aaaa_mm_dd(db):
    jobs_repo.crear_job(db, match_id="m1", fecha="20261029", chat_id="c", user_id="u")
    jobs_repo.registrar_espera(db, match_id="m2", fecha="20261029", chat_id="c", user_id="u2")
    jobs_repo.crear_job_app(db, match_id="m3", fecha="20261029", device_id="d", plan="free")
    fechas = {f for (f,) in db.execute(text("select fecha_partido from jobs")).fetchall()}
    assert fechas == {"2026-10-29"}


def test_el_ayudante_tolerante_devuelve_none_en_vez_de_romper():
    assert fecha_bd_o_none("20261029") == "2026-10-29" and fecha_bd_o_none("2026-10-29") == "2026-10-29"
    assert fecha_bd_o_none("basura") is None and fecha_bd_o_none(None) is None and fecha_bd_o_none("20261340") is None
    assert normalizar_fecha_bd(" 20260101 ") == "2026-01-01"


# ---------------------------------------------------------------- la migración sobre lo ya guardado
def _datos_viejos(s) -> None:
    """Deja en cada tabla una fila AAAAMMDD (como las de la base real), una ISO y, en jobs, una basura de 8 dígitos que NO es un día."""
    _laboratorio(s, "2026-10-29")
    jobs_repo.crear_job(s, match_id="m1", fecha="2026-10-29", chat_id="c", user_id="u")
    jobs_repo.crear_job(s, match_id="m2", fecha="2026-10-30", chat_id="c", user_id="u")
    s.add(HistorialPrediccionWeb(user_id="u", partido_id="x", fecha="2026-09-25", resultado_json="{}", creado_en="2026-09-25"))
    s.add(PrediccionVarianteAgente(user_id="u", fecha="2026-09-27", local="A", visitante="B", via="ai_scout", respuesta_cruda="r", resultado_json=json.dumps({}), creado_en="2026-09-27"))
    s.commit()
    # lo «viejo»: se reescribe a mano al formato corto, como lo dejaron los escritores de antes
    s.execute(text("update pronosticos_experimentales set fecha_partido='20261029'"))
    s.execute(text("update jobs set fecha_partido='20261029' where match_id='m1'"))
    s.execute(text("update jobs set fecha_partido='99999999' where match_id='m2'"))
    s.execute(text("update historial_predicciones_web set fecha='20250925'"))
    s.execute(text("update predicciones_variantes_agente set fecha='20260927'"))
    s.commit()


def _subir_a_head(url_sqlite: str, monkeypatch) -> None:
    """`alembic upgrade` reconfigura el logging y apaga los registros de TODO el proceso: sin restaurarlos, las pruebas que leen registros (`caplog`) y corren después en el mismo
    trabajador de xdist fallan (visto el 2026-12-02: `'jx' in ''`). Es la misma protección de `base_migrada`."""
    import logging

    estado = {n: lg.disabled for n, lg in logging.root.manager.loggerDict.items() if isinstance(lg, logging.Logger)}
    monkeypatch.setattr(settings, "DATABASE_URL", url_sqlite)
    try:
        command.upgrade(Config("backend/api/alembic.ini"), "head")
    finally:
        for nombre, desactivado in estado.items():
            logging.getLogger(nombre).disabled = desactivado


def test_la_migracion_convierte_lo_viejo_deja_la_basura_y_se_puede_repetir(base_migrada, monkeypatch, tmp_path):
    s = base_migrada(REVISION_ANTERIOR)()
    url = str(s.get_bind().url)
    _datos_viejos(s)
    s.close()
    _subir_a_head(url, monkeypatch)
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    s = sessionmaker(bind=create_engine(url))()
    uno = lambda sql: s.execute(text(sql)).scalar()  # noqa: E731
    assert uno("select fecha_partido from pronosticos_experimentales") == "2026-10-29"
    assert uno("select fecha_partido from jobs where match_id='m1'") == "2026-10-29"
    assert uno("select fecha from historial_predicciones_web") == "2025-09-25"
    assert uno("select fecha from predicciones_variantes_agente") == "2026-09-27"
    assert uno("select fecha_partido from jobs where match_id='m2'") == "99999999", "una basura de 8 dígitos no se adivina: se deja como está"
    s.close()
    _subir_a_head(url, monkeypatch)  # idempotente: volver a correrla no cambia nada
    s = sessionmaker(bind=create_engine(url))()
    assert s.execute(text("select count(*) from jobs where fecha_partido = '2026-10-29'")).scalar() == 1
    s.close()


def test_la_migracion_no_toca_la_cache_de_fixtures_que_habla_en_aaaammdd(base_migrada, monkeypatch):
    s = base_migrada(REVISION_ANTERIOR)()
    url = str(s.get_bind().url)
    s.execute(text("insert into fixture_id_cache (match_id, fecha, creado_en) values ('f1', '20260925', '2026-09-25')"))
    s.commit()
    s.close()
    _subir_a_head(url, monkeypatch)
    from sqlalchemy import create_engine

    with create_engine(url).connect() as con:
        assert con.execute(text("select fecha from fixture_id_cache where match_id='f1'")).scalar() == "20260925"


# ---------------------------------------------------------------- el filtro que se rompía
def test_el_filtro_por_texto_de_acierto_por_dia_ya_no_pierde_filas_de_octubre(db):
    from backend.api.services import acierto_por_liga as srv

    f = _laboratorio(db, "20261029")  # llega en formato corto; queda como 2026-10-29
    f.goles_local_real, f.goles_visitante_real = 2, 0
    db.commit()
    r = srv.por_dia(db, dias=30, hoy="2026-11-10")
    assert r["disponible"] is True and r["dias"] == [{"fecha": "2026-10-29", "n": 1, "aciertos": 1}]
