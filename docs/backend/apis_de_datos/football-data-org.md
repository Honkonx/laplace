# Catálogo: football-data.org

**Fecha de lectura:** 2026-12-09

**Fuente oficial:** https://docs.football-data.org/general/v4/index.html (precios: https://www.football-data.org/pricing)

**Base:** https://api.football-data.org/v4 (inferida de los ejemplos de la documentación; la página índice no la declara). Autenticación por cabecera `X-Auth-Token`. Todas las rutas son `GET`.

**Plan y límites:**
- Plan gratis: 12 competiciones, 10 llamadas por minuto, tablas y partidos incluidos, marcadores y calendario con retraso. La lista de las 12 competiciones no está publicada.
- La política y la página de precios se contradicen sobre el plan Standard: 30 por minuto en la política y 60 en precios. No se resolvió con lo leído.
- Sin autenticar: 100 peticiones por 24 horas, solo áreas y competiciones (política).
- Planes de pago desde 12 € al mes (Free w/ Livescores). El código de Laplace no usa ningún plan de pago.
- La restricción por temporada en el plan gratis (403 «restricted» antes de 2023) figura en una nota del repositorio; no aparece en la documentación leída.

**Cómo se leyó:** WebFetch del 2026-12-09 sobre `docs.football-data.org/general/v4/*` y `www.football-data.org/pricing`. `standings.html` dio 404: se usó el ejemplo de `competition.html`. Los términos (`www.football-data.org/terms`) dieron 404 el 2026-11-17 y no se reintentaron hoy. `head2head`, el recurso Trend y la lista de áreas no se leyeron o no tienen campos. Respaldo: lectura previa del 2026-11-17 de las hojas de proveedores (no versionadas). No se hizo ninguna petición a la API.

## Endpoints

Clasificación: *usado siempre* = en el camino de producción; *usado poco* = solo en scripts manuales, pruebas o respaldos; *guardado sin uso* = se lee o se guarda y ningún consumidor del motor lo usa; *descartado al guardar* = se lee y se tira; *no usado* = ni se lee en el código.

| Endpoint | URL oficial | Fecha | Marca | Parámetros | Campos | Límite y coste | Plan gratis | Clasificación | Destino |
|---|---|---|---|---|---|---|---|---|---|
| `GET /v4/competitions` | https://api.football-data.org/v4/competitions | 2026-12-09 | [C~] | `areas` (IDs separados por coma) | sin cuerpo en la página | 10 llamadas por minuto en plan gratis; sin coste por petición | sí | no usado | ninguno |
| `GET /v4/competitions/{id}` | https://api.football-data.org/v4/competitions/{id} | 2026-12-09 | [C~] | ninguno | area, id, name, code, type, emblem, currentSeason, seasons, lastUpdated | 10 por minuto (gratis) | sí | usado poco (prueba del panel de conexiones con código PD, `backend/api/core/conexiones.py:113-114`) | ninguno |
| `GET /v4/competitions/{code}/standings` | https://api.football-data.org/v4/competitions/{code}/standings | 2026-12-09 | [C~] | `season` (\d{4}), `matchday` (\d{2}), `date` (yyyy-MM-dd); el código no envía ninguno | filters, area, competition, season, standings[] con table[]: position, team, playedGames, form, won, draw, lost, points, goalsFor, goalsAgainst, goalDifference | 1 petición por consulta; un reintento ante 429 con Retry-After (`backend/api/services/_http_retry.py:110-119`) | sí (tabla y forma incluidas, precios) | usado siempre (`backend/api/services/standings_fetch.py:40`, desde el refresco `refresco_cuotas.py:112` y el análisis `analisis_completo_enriquecimiento.py:34`; también sondeo diario `source_health.py:55`) | caché `standings:{code}:{season}` con TTL de 24 h (`standings_fetch.py:33`, `backend/api/db/cache.py:27`) |
| `GET /v4/competitions/{code}/scorers` | https://api.football-data.org/v4/competitions/{code}/scorers | 2026-12-09 | [C~] | `season`, `matchday`; `filters.limit` observado y no documentado | count, filters, competition, season, scorers[] con player, team, goals, assists, penalties | 10 por minuto (política) | [?] no verificado para este endpoint | no usado | ninguno |
| `GET /v4/competitions/{code}/matches` | https://api.football-data.org/v4/competitions/{code}/matches | 2026-12-09 | [C~] | `season` (\d{4}; por defecto la temporada en curso), `matchday`, `status`, `dateFrom`, `dateTo` (yyyy-MM-dd), `stage`, `group` | filters, resultSet, competition, matches[] (ver Campos) | 10 por minuto (gratis) | sí (partidos incluidos, precios) | usado poco (descarga manual `backend/data/scripts/descargar_football_data_org.py:70`; parser `backend/data/scripts/fuentes_extra.py:126-147`) | JSON crudo en `datos/football-data-org/raw/<COMP>_<AÑO>.json` (`descargar_football_data_org.py:30,67,75`); luego filas de `datos/football-data/partidos.csv` (`fuentes_extra.py:126-147`, `backend/data/scripts/normalizar_football_data.py:306`) |
| `GET /v4/competitions/{code}/teams` | https://api.football-data.org/v4/competitions/{code}/teams | 2026-12-09 | [C~] | `season` | sin cuerpo en la página | 10 por minuto (gratis) | [?] no verificado | no usado | ninguno |
| `GET /v4/teams/{id}` | https://api.football-data.org/v4/teams/{id} | 2026-12-09 | [C~] | ninguno | area, id, name, shortName, tla, crest, address, website, founded, clubColors, venue, runningCompetitions, coach, marketValue, squad, staff, lastUpdated | 10 por minuto (gratis) | [?] no verificado | no usado | ninguno |
| `GET /v4/teams` | https://api.football-data.org/v4/teams | 2026-12-09 | [C~] | ninguno documentado | sin campos documentados | 10 por minuto (gratis) | [?] no verificado | no usado | ninguno |
| `GET /v4/teams/{id}/matches` | https://api.football-data.org/v4/teams/{id}/matches | 2026-12-09 | [C~] | dateFrom, dateTo (yyyy-MM-dd), season (\d{4}), status, venue (HOME o AWAY), limit (de 1 a 500; por defecto 100) | filters, resultSet, matches[] | 10 por minuto (gratis) | [?] no verificado | no usado | ninguno |
| `GET /v4/persons/{id}` | https://api.football-data.org/v4/persons/{id} | 2026-12-09 | [C~] | ninguno | id, name, firstName, lastName, dateOfBirth, nationality, position, shirtNumber, lastUpdated, currentTeam | 10 por minuto (gratis) | [?] no verificado | no usado | ninguno |
| `GET /v4/persons/{id}/matches` | https://api.football-data.org/v4/persons/{id}/matches | 2026-12-09 | [C~] | lineup (STARTING o BENCH), e (GOAL, ASSIST, SUB_IN, SUB_OUT), dateFrom, dateTo, competitions (códigos separados por coma), limit (de 1 a 100; por defecto 15), offset | filters, resultSet, aggregations, person, matches[] | 10 por minuto (gratis) | [?] no verificado | no usado | ninguno |
| `GET /v4/matches` | https://api.football-data.org/v4/matches | 2026-12-09 | [C~] | ids, date, dateFrom y dateTo (van juntos), status (incluye el pseudoestado LIVE) | objeto partido (ver Campos) | 10 por minuto (gratis) | [?] no verificado | no usado (el código usa la ruta por competición) | ninguno |
| `GET /v4/matches/{id}` | https://api.football-data.org/v4/matches/{id} | 2026-12-09 | [C~] | ninguno | objeto partido (ver Campos) | 10 por minuto (gratis) | [?] no verificado | no usado | ninguno |
| `GET /v4/matches/{id}/head2head` | https://api.football-data.org/v4/matches/{id}/head2head | 2026-12-09 | [?] | no leído | no leído | no leído | [?] | no usado (solo lo prueba `backend/scripts/muestrear_apis.py:73`) | ninguno |
| `GET /v4/areas/{id}` | https://api.football-data.org/v4/areas/{id} | 2026-12-09 | [C~] | ninguno | id, name, code, flag, parentAreaId, parentArea, childAreas[] | 10 por minuto (gratis) | [?] no verificado | no usado | ninguno |
| `GET /v4/areas` | https://api.football-data.org/v4/areas | 2026-12-09 | [?] | no documentado en la página | no leído | no leído | [?] | no usado | ninguno |
| Recurso Trend | https://docs.football-data.org/general/v4/index.html (solo aparece en la navegación) | 2026-12-09 | [?] | no leído | no leído | no leído | [?] | no usado | ninguno |

## Campos

| Campo | Endpoint | Clasificación | Destino |
|---|---|---|---|
| standings[].table[].position (posición en la tabla) | competitions/{code}/standings | usado siempre (`backend/api/services/standings_fetch.py:96`) | variable `posicion` del resumen para el análisis (`standings_fetch.py:96`); caché de standings con TTL de 24 h |
| table[].form (forma reciente, por ejemplo WWDLW) | competitions/{code}/standings | usado siempre (`standings_fetch.py:97`; `_forma_wins` en `standings_fetch.py:54-56`) | variable `victorias` y texto del resumen (`standings_fetch.py:97-102`); caché de 24 h |
| table[].playedGames, won, draw y lost (partidos y resultados) | competitions/{code}/standings | usado siempre (`standings_fetch.py:100-101`) | texto del resumen para el análisis; caché de 24 h |
| table[].points, goalsFor y goalsAgainst | competitions/{code}/standings | usado siempre (`standings_fetch.py:100-102`) | texto del resumen para el análisis; caché de 24 h |
| table[].goalDifference | competitions/{code}/standings | usado siempre (`standings_fetch.py:103`) | texto del resumen para el análisis; caché de 24 h |
| table[].team.name | competitions/{code}/standings | usado siempre (`standings_fetch.py:76` y `:79`, emparejamiento por nombre) | comparación en memoria; no se guarda aparte |
| table[].team.shortName, tla y crest (escudo) | competitions/{code}/standings | no usado | ninguno |
| standings[].stage, type y group | competitions/{code}/standings | no usado (solo se toma el primer grupo, `standings_fetch.py:73`) | ninguno |
| matches[].utcDate (instante del partido en UTC) | competitions/{code}/matches | usado poco (`fuentes_extra.py:145-146`) | `fecha` y `hora` del CSV canónico (la hora guardada es UTC; ver Diferencias) |
| matches[].status (solo se toman los FINISHED) | competitions/{code}/matches | usado poco (`fuentes_extra.py:135`) | filtro; no se guarda |
| matches[].score.duration | competitions/{code}/matches | usado poco (`fuentes_extra.py:139`) | elige fullTime o regularTime; no se guarda |
| matches[].score.fullTime (goles si duration es REGULAR) | competitions/{code}/matches | usado poco (`fuentes_extra.py:139-140`) | `goles_local` y `goles_visitante` del CSV canónico (`fuentes_extra.py:147`) |
| matches[].score.regularTime (goles a 90 minutos cuando hubo prórroga o penales) | competitions/{code}/matches | usado poco (`fuentes_extra.py:139-140`) | `goles_local` y `goles_visitante` del CSV canónico |
| matches[].season.startDate | competitions/{code}/matches | usado poco (`fuentes_extra.py:144`) | `temporada` del CSV canónico |
| matches[].homeTeam.name y awayTeam.name | competitions/{code}/matches | usado poco (`fuentes_extra.py:147`) | `local` y `visitante` del CSV canónico |
| competition.code o filters.competition | competitions/{code}/matches | usado poco (`fuentes_extra.py:129-130`) | `liga_codigo` mediante `FOOTBALL_DATA_ORG_CODIGOS` (`fuentes_extra.py:50`) |
| matches[].id, minute, injuryTime, attendance, venue, matchday, stage, group, lastUpdated y area | matches y competitions/{code}/matches | no usado | ninguno |
| matches[].odds (homeWin, draw, awayWin) | matches | no usado (el plan que lo entrega no está confirmado [?]) | ninguno |
| matches[].statistics (corner_kicks, ball_possession, shots, yellow_cards, red_cards) | matches | no usado (la página de precios lo asocia al Statistic Add-On [C~]) | ninguno |
| matches[].goals, bookings, substitutions, referees, lineup, bench, formation, coach y leagueRank | matches | no usado | ninguno |
| count y filters.limit | competitions/{code}/scorers | no usado | ninguno |
| Cabecera X-RequestsAvailable y X-RequestCounter-Reset | todas las respuestas | no usado (`backend/api/services/ops_senales.py:30-31` busca otros nombres) | ninguno |

## Diferencias documentación ↔ código

- **Temporada:** `backend/api/services/standings_fetch.py:40` no envía `season` a la URL; `season` solo entra en la clave de caché (`standings_fetch.py:33`). Los llamadores pasan `"current"` (`refresco_cuotas.py:39` y `:112`) o `apifootball_season` con `"current"` de respaldo (`analisis_completo_enriquecimiento.py:34`). La documentación dice que `season` selecciona la temporada: pedir otra temporada guardaría la tabla en curso bajo la clave de la temporada pedida. [?] Sin prueba contra la API.
- **Límite por minuto:** la política dice 30 por minuto en Standard y la página de precios 60. El código no usa planes de pago, así que hoy no afecta.
- **Restricción por temporada:** `backend/data/scripts/descargar_football_data_org.py:2-7` anota un 403 «restricted» antes de 2023 (medido el 2026-10-06, según esa misma nota). La documentación leída no lo dice. [?] Sin verificar en la fuente.
- **Cabeceras de cuota:** la documentación habla de `X-RequestsAvailable` y `X-RequestCounter-Reset`. El monitor busca `x-requests-available-day` y otros nombres (`ops_senales.py:30-31`). La cuota de football-data.org no se anota.
- **CUP y PLAYOFFS:** competition.html dice que devuelven 404 sin dar contexto. El código usa `CL` como tabla (`backend/api/services/ligas.py:124`) y descarga `CL` y `CLI` (`descargar_football_data_org.py:31`). Posible conflicto sin prueba. [?]
- **Hora de los partidos:** `fuentes_extra.py:146` guarda `utcDate[11:16]`, la hora en UTC, en la columna `hora` del CSV canónico. La de football-data.co.uk es la que trae el CSV (`normalizar_football_data.py:207`). La zona de esa columna no está declarada. [?] El motor no la lee (`backend/api/ml/datos.py`).
- **Pruebas de muestreo:** `backend/scripts/muestrear_apis.py:70` y `:73` piden `competitions/PL/matches` y `matches/{id}/head2head`. Es un script de muestreo, no producción.
- **Atribución y uso comercial:** no aparecen en las páginas leídas. No se comprobó si el repositorio muestra atribución a football-data.org. [?]

## Sin verificar

- `standings.html` (página propia de la tabla): 404 en https://docs.football-data.org/general/v4/standings.html.
- Términos y licencia: https://www.football-data.org/terms dio 404 el 2026-11-17 y no se reintentó hoy. Sin verificar: licencia de datos, uso comercial, entrenamiento de modelos, atribución y almacenamiento.
- `head2head`, el recurso Trend y la lista de áreas (https://docs.football-data.org/general/v4/index.html): no leídos.
- `GET /v4/teams` (lista): sin parámetros ni campos documentados.
- Lista de las 12 competiciones del plan gratis: no publicada en https://www.football-data.org/pricing.
- Significado de `X-RequestsAvailable` y `X-RequestCounter-Reset`: solo nombrados en https://docs.football-data.org/general/v4/lookup_tables.html.
- Tabla de errores (403 «restricted», 404 por tipo de competición): no leída.
- Temporadas accesibles en el plan gratis: solo lo que el repositorio anota.
- Estados de partido: lookup_tables lista EXTRA_TIME y PENALTY_SHOOTOUT, que la página de partidos no lista. No resuelto.
- Campo `permission` (valor «TIER_THREE» en los ejemplos): significado no explicado.
- Texto literal: los datos marcados [C~] pasaron por el extractor de WebFetch. Para citar una cláusula, copiar la frase a mano.

## Nota de contraste con la base (2026-12-09)
`table[].form` figura «usado siempre» porque el código lo lee, pero llega `null` en 9 de 9 cargas guardadas en la base real (`backend/scripts/inventario_campos_api.py`): en la práctica no aporta forma. La forma real sale de `tabla_propia.py` solo si esta fuente falla; cambiarlo es nivel 3 (ver `OPORTUNIDADES.md`).
