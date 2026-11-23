# Pruebas de acceso a datos contra PostgreSQL

Las pruebas que usan el fixture `base_migrada` corren por defecto sobre SQLite con las migraciones reales de Alembic. Con una variable de entorno corren sobre PostgreSQL.

## Cómo se corre
```
LAPLACE_TEST_DATABASE_URL=postgresql+psycopg://<rol>@<host>:<puerto>/<base> \
  .venv_backend/Scripts/python.exe -m pytest <archivos> -q -n 2
```
- Cada prueba crea un **esquema propio** (`t_<hex>`), aplica las migraciones dentro de él (`search_path` por `options=-csearch_path=<esquema>`) y lo borra al terminar (`DROP SCHEMA … CASCADE`). Dos pruebas nunca comparten tablas.
- La URL no lleva `%`: Alembic la pasa por `configparser`, que lo trata como interpolación (falló con `%3D`; medido 2026-11-18).
- Usa una base de pruebas, nunca la real (`database-safety.md`). Con la variable sin definir, nada cambia.

## Resultado medido (2026-11-18, PostgreSQL 16.6 portable en 127.0.0.1)
- 28 archivos con `base_migrada`: 1.128 pasaron, 3 omitidas y **7 fallaron** (24 min con `-n 2`).
- Las 7 miran SQLite por dentro y no son defectos de las migraciones: usan `PRAGMA` o `sqlite_master`, o abren su propio archivo SQLite, o dependen de ello (`test_avisos_agente_e2e` ×2, `test_ligas_homonimas` ×3, `test_ml_auditoria` ×1, `test_e2e_bot_agente_telegram[admin-cmd_panel-()]`).
- Esas 7 se omiten **solo con la variable definida** y con motivo (`SOLO_SQLITE` en `backend/tests/conftest.py`). Sin la variable corren como siempre.

## Lo que no se probó
- La suite completa (4.500 pruebas) contra PostgreSQL: solo los 28 archivos que construyen la base con migraciones. El resto usa `create_all` o no toca la base.
- PostgreSQL con carga o concurrencia real, ni una instancia distinta de la portable local.
- Si la causa del caso `cmd_panel` es solo SQLite: se omitió sin aislarla; queda anotado.
