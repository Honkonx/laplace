# Referencia de trabajos programados

> Generado por `backend/scripts/generar_referencia_docs.py` a partir del código. No se edita a mano: se regenera con ese script (una prueba avisa si quedó desactualizado).

El planificador (APScheduler) corre dentro del backend, en la zona horaria de Chile (`America/Santiago`). Cada trabajo también se puede lanzar a mano por `POST /api/v1/scheduler/...` (ver la referencia de la API).

| Id | Cuándo | Función | Qué hace |
|---|---|---|---|
| `fuentes_deportivas_health` | hour=7, minute=30 | `_job_verificar_fuentes` | — |
| `resultados_actuales` | hour=6, minute=15 | `_job_actualizar_resultados_actuales` | — |
| `estado_vivo_modelo` | hour=6,13, minute=40 | `_job_estado_vivo` | — |
| `avisos_favoritos` | hour=8, minute=30 | `_job_avisos_favoritos` | — |
| `avisos_resultados` | hour=11,15,19,21, minute=10 | `_job_avisos_resultados` | — |
| `laplace_agents_autoeval` | hour=8, minute=0 | `_job_laplace_agents` | — |
| `modelo_laplace_sombra` | hour=7,16, minute=45 | `_job_modelo_laplace` | — |
| `modelo_laplace_reentreno` | day_of_week=sun, hour=4, minute=30 | `_job_reentreno_laplace` | — |
| `wfd_top_picks` | hour=9, minute=0 | `_job_top_picks` | — |
| `wfe_resultados_2h` | hour=*/2, minute=0 | `_job_resultados` | — |
| `wfe_resultados_7am` | hour=7, minute=0 | `_job_resultados` | — |
| `verificar_partidos` | minute=*/10 | `_job_verificar_partidos` | — |
| `informe_semanal` | day_of_week=sun, hour=21, minute=30 | `_job_informe_semanal` | — |
| `informe_diario` | hour=21, minute=30 | `_job_informe_diario` | — |
| `informe_diario_ayer` | hour=9, minute=30 | `_job_informe_diario` | — |
| `ciclo_agente` | minute=*/30 | `_job_ciclo_agente` | — |
| `ops_latido` | minute=* | `_job_latido` | — |
| `ops_revision_modelo` | minute=5 | `_job_revision_modelo` | — |
| `refresco_cuotas` | hour=7,15, minute=15 | `_job_refresco_cuotas` | — |
| `colector_resultados` | hour=2,12, minute=30 | `_job_colectar_resultados` | — |
| `reajuste_modelos` | day_of_week=sun, hour=3, minute=30 | `_job_reajustar_modelos` | — |
| `mantenimiento_jobs_colgados` | minute=*/15 | `_job_reset_jobs_colgados` | — |
| `purga_datos_viejos` | hour=4, minute=0 | `_job_purga_datos_viejos` | — |
