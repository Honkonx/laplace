"""Leer el estado del esquema (cada 10 minutos, desde `/health`) no llena el registro de mensajes de `alembic` («Context impl SQLiteImpl», «Will assume non-transactional DDL»):
el 2026-11-23 fueron unas 1.300 líneas en un día de prueba (D7). Aplicar una migración sí sigue registrando lo suyo."""
from __future__ import annotations

import logging

from backend.api.core import esquema


def test_leer_el_estado_no_deja_mensajes_de_alembic_en_el_registro(caplog, tmp_path):
    url = f"sqlite:///{(tmp_path / 'vacia.db').as_posix()}"
    with caplog.at_level(logging.INFO):
        esquema.estado_esquema(url)
        esquema.estado_esquema(url)
    assert [r for r in caplog.records if r.name.startswith("alembic")] == []


def test_el_nivel_de_alembic_se_restituye_despues_de_leer_el_estado(tmp_path):
    logger = logging.getLogger("alembic.runtime.migration")
    logger.setLevel(logging.INFO)
    esquema.estado_esquema(f"sqlite:///{(tmp_path / 'vacia.db').as_posix()}")
    assert logger.level == logging.INFO
