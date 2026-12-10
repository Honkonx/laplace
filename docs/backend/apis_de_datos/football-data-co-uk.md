# Catálogo: football-data.co.uk

**Fecha de lectura:** 2026-12-09

**Fuente oficial:** https://www.football-data.co.uk/data.php (columnas: https://www.football-data.co.uk/notes.txt)

**Base:** https://www.football-data.co.uk. Sin clave ni autenticación. Las rutas de los CSV son relativas a la base.

**Plan y límites:**
- Gratis y sin clave. data.php dice «My data is free, but for those who need access to more via a subscription API service» (texto leído el 2026-11-17).
- El uso declarado en data.php es para particulares, no para productos comerciales ni de entrenamiento con bots, scrapers o IA (ver Licencia).
- Cobertura: 11 ligas principales y 16 ligas extra; las extra traen resultados y cuotas de cierre desde 2012/13 (data.php, [C~]).
- Sin límite de peticiones publicado. `example.csv` respondió 429 el 2026-12-09.
- Las cuotas de apertura y de cierre no son de un instante exacto: se recogen los viernes (fin de semana) y los martes (entre semana) (notes.txt, [C~]).

**Cómo se leyó:** WebFetch del 2026-12-09 sobre data.php y notes.txt. notes.txt devolvió un resumen de columnas, no el texto literal. `example.csv` dio 429 y no se reintentó. disclaimer.php y el pie de página se leyeron el 2026-11-17. Los patrones `mmz4281/` y `new/` no aparecen en data.php ni en notes.txt: se describen por el código. No se descargó ningún CSV de liga. Respaldo: lectura previa del 2026-11-17 (no versionada).

## Endpoints

Clasificación: *usado siempre* = en el camino de producción; *usado poco* = solo en scripts manuales, pruebas o respaldos; *guardado sin uso* = se lee o se guarda y ningún consumidor del motor lo usa; *descartado al guardar* = se lee y se tira; *no usado* = ni se lee en el código.

| Endpoint | URL oficial | Fecha | Marca | Parámetros | Campos | Límite y coste | Plan gratis | Clasificación | Destino |
|---|---|---|---|---|---|---|---|---|---|
| `mmz4281/{SSSS}/{DIV}.csv` (ligas europeas, una por temporada; SSSS = 2425 para 2024/25) | https://www.football-data.co.uk/mmz4281/{SSSS}/{DIV}.csv | 2026-12-09 | [?] | SSSS (temporada) y DIV (código de liga, por ejemplo E0, SP1, D1, I1, F1) | Div, Date, Time, HomeTeam, AwayTeam, FTHG, FTAG, FTR, estadísticas, cuotas y totales (ver Campos) | sin límite publicado y sin coste; el actualizador de la capa «actual» (no publicado):201-212` no pone pausa entre descargas | sí (gratis; uso declarado para particulares) | usado siempre (el actualizador de la capa «actual» (no publicado):208`, job diario de las 06:15 Chile en `backend/api/jobs_programados.py:237`, activo por defecto en `backend/api/core/config.py:107`); usado poco en la carga histórica (`backend/data/scripts/descargar_football_data.py:120`) | capa `actual`, `SALIDA = datos.RUTA_ACTUAL` (el actualizador de la capa «actual» (no publicado):28`); histórico en `raw/<DIV>/<SSSS>.csv` (`descargar_football_data.py:39,121`) y después en `partidos.csv` (`backend/data/scripts/normalizar_football_data.py:47,71-83`) |
| `new/{PAIS}.csv` (ligas de otros países; todas las temporadas del país) | https://www.football-data.co.uk/new/{PAIS}.csv | 2026-12-09 | [?] | PAIS (código de tres letras: ARG, AUT, BRA, CHN, DNK, FIN, IRL, JPN, MEX, NOR, POL, ROU, RUS, SWE, SWZ, USA) | Country, League, Season, Date, Time, Home, Away, HG, AG, Res, PSC*, MaxC* y AvgC* (ver Campos) | sin límite publicado; sin pausa entre descargas (el actualizador de la capa «actual» (no publicado):211`) | sí | usado siempre (el actualizador de la capa «actual» (no publicado):211`) | capa `actual` (el actualizador de la capa «actual» (no publicado):28`); formato leído por `backend/data/scripts/normalizar_football_data.py:12,235-239` |
| `notes.txt` (documento de columnas) | https://www.football-data.co.uk/notes.txt | 2026-12-09 | [C~] | ninguno | define las columnas de los CSV (ver Campos) | sin límite publicado | sí | no usado (el código no lo lee; solo lo pide la prueba `backend/scripts/muestrear_apis.py:76`) | ninguno |
| `data.php` (página de descargas y condiciones de uso) | https://www.football-data.co.uk/data.php | 2026-12-09 | [C~] | ninguno | enlaces a las ligas, `example.csv`, `notes.txt`, `ratings.pdf` y API de terceros; texto de uso | 429 en el primer intento del 2026-11-17; respondió a la primera el 2026-12-09 | sí | no usado (fuente de la cláusula de uso, ver Licencia) | ninguno |
| `disclaimer.php` (aviso legal) | https://www.football-data.co.uk/disclaimer.php | 2026-12-09 | [C] | ninguno | solo el «Liability Disclaimer» (leído el 2026-11-17) | sin límite publicado | sí | no usado | ninguno |
| `example.csv` (archivo de ejemplo) | https://www.football-data.co.uk/example.csv | 2026-12-09 | [?] | ninguno | no leído (429) | 429 Too Many Requests el 2026-12-09 | sí [?] | no usado | ninguno |
| `downloadm.php` (descarga masiva de las ligas principales) | https://www.football-data.co.uk/downloadm.php | 2026-12-09 | [?] | no leído | no leído | no leído | sí [?] | no usado | ninguno |
| `matches.php` (partidos próximos) | https://www.football-data.co.uk/matches.php | 2026-12-09 | [?] | no leído | no leído | no leído | sí [?] | no usado | ninguno |
| `all_new_data.php` (resultados de todas las divisiones de ligas extra) | https://www.football-data.co.uk/all_new_data.php | 2026-12-09 | [?] | no leído | no leído | no leído | sí [?] | no usado | ninguno |
| `matches_new_leagues.php` (últimos partidos de ligas extra) | https://www.football-data.co.uk/matches_new_leagues.php | 2026-12-09 | [?] | no leído | no leído | no leído | sí [?] | no usado | ninguno |
| `ratings.pdf` (guía de ratings) | https://www.football-data.co.uk/ratings.pdf | 2026-12-09 | [?] | no leído | no leído | no leído | sí [?] | no usado | ninguno |
| `thestatsapi.php` (API de terceros «Football API» vía TheStatsAPI, sin precio publicado) | https://football-data.co.uk/thestatsapi.php | 2026-12-09 | [?] | no leído | no leído | sin precio publicado | [?] | no usado | ninguno |
| `odds-api.php` (API de cuotas de terceros, sin precio publicado) | https://football-data.co.uk/odds-api.php | 2026-12-09 | [?] | no leído | no leído | sin precio publicado | [?] | no usado | ninguno |

## Campos

Significado según notes.txt (resumen del extractor, [C~]). Lo que no figura en notes.txt se marca [?].

| Campo | Endpoint | Clasificación | Destino |
|---|---|---|---|
| `Div` (división de la liga) | mmz4281 | no usado (la liga sale del código del archivo, `normalizar_football_data.py:217`) | ninguno |
| `Date` (fecha dd/mm/aa) | mmz4281, new | usado siempre (`normalizar_football_data.py:193`) | `fecha` del CSV canónico (`normalizar_football_data.py:206`) |
| `Time` (hora de inicio) | mmz4281, new | guardado sin uso (`normalizar_football_data.py:207`; el actualizador de la capa «actual» (no publicado):81`) | `hora` del CSV canónico; solo se ordena (`normalizar_football_data.py:301`); no la lee `backend/api/ml/datos.py` |
| `HomeTeam` (local) y `AwayTeam` (visitante) | mmz4281 | usado siempre (`normalizar_football_data.py:207-208,219`) | `local`, `local_canon`, `visitante` y `visitante_canon` del CSV canónico |
| `FTHG` (alias HG en new/; goles del local a tiempo completo) y `FTAG` (alias AG; goles del visitante) | mmz4281, new | usado siempre (`normalizar_football_data.py:199,219,239`) | `goles_local` y `goles_visitante` del CSV canónico; `gl` y `gv` en `backend/api/ml/datos.py:74-100` |
| `FTR` (alias Res; resultado H, D o A) | mmz4281, new | usado poco (solo comprueba la coherencia, `normalizar_football_data.py:203,211`; el resultado guardado sale de los goles, `:202`) | `resultado` del CSV canónico (derivado de los goles) |
| `HTHG`, `HTAG` y `HTR` (goles y resultado al descanso) | mmz4281 | no usado | ninguno |
| `Attendance` (asistencia) | mmz4281 | no usado | ninguno |
| `Referee` (árbitro) | mmz4281 | guardado sin uso (`normalizar_football_data.py:225`) | `arbitro` del CSV canónico y de la capa en vivo (`backend/api/ml/vivo.py:36`); el motor no lo lee |
| `HS` y `AS` (tiros del local y del visitante) | mmz4281 | usado siempre (`normalizar_football_data.py:88`; `backend/api/ml/datos.py:89`; variable `tiros` del modelo V1.1 en `backend/api/ml/laplace/entrenamiento.py:31`) | `tiros_local` y `tiros_visit` del CSV canónico; `tl` y `tv` en `ml/datos.py` |
| `HST` y `AST` (tiros a puerta) | mmz4281 | usado siempre (`normalizar_football_data.py:88-89`; `ml/datos.py:90`) | `tiros_arco_local` y `tiros_arco_visit`; `al` y `av` en `ml/datos.py` |
| `HHW` y `AHW` (veces que el palo fue golpeado) | mmz4281 | no usado | ninguno |
| `HC` y `AC` (córners) | mmz4281 | guardado sin uso (`normalizar_football_data.py:89`) | `corners_local` y `corners_visit` del CSV canónico y de la capa en vivo (`backend/api/ml/vivo.py:35`); el motor no los lee |
| `HF` y `AF` (faltas cometidas) | mmz4281 | no usado | ninguno |
| `HFKC` y `AFKC` (tiros libres concedidos, incluye faltas y fueras de juego) | mmz4281 | no usado | ninguno |
| `HO` y `AO` (fueras de juego) | mmz4281 | no usado | ninguno |
| `HY` y `AY` (tarjetas amarillas) | mmz4281 | guardado sin uso (`normalizar_football_data.py:90`) | `amarillas_local` y `amarillas_visit`; el motor no las lee |
| `HR` y `AR` (tarjetas rojas) | mmz4281 | guardado sin uso (`normalizar_football_data.py:90`) | `rojas_local` y `rojas_visit`; el motor no las lee |
| `HBP` y `ABP` (puntos de tarjetas) | mmz4281 | no usado | ninguno |
| `HxG` y `AxG` (goles esperados) | mmz4281 | no usado | ninguno |
| Casas de apertura sin lectura: 1XB, BF, BFD, BMGM, BV, BS, BW, CL, GB, IW, LB, SK, SO, SB, SJ, SY, VC, WH, BFE (cuotas H, D y A de cada casa) | mmz4281 | no usado | ninguno |
| `B365H`, `B365D` y `B365A` (casa B365, apertura) | mmz4281 | usado poco (`normalizar_football_data.py:94` → `ap_b365`; `backend/api/ml/laplace/repeticion.py:40`) | `ap_b365_h`, `ap_b365_d`, `ap_b365_a` del CSV canónico; `ap_b365` en `ml/datos.py:20` |
| `PSH`, `PSD` y `PSA` (casa PS, apertura; el código la llama pinnacle) | mmz4281 | usado poco (`normalizar_football_data.py:94` → `ap_pinnacle`; `repeticion.py:40`) | `ap_pinnacle_h`, `ap_pinnacle_d`, `ap_pinnacle_a`; `ap_pinnacle` en `ml/datos.py:20` |
| `PP` (casa PP, apertura; respaldo de PS en la actualización diaria) | mmz4281 | usado poco (el actualizador de la capa «actual» (no publicado):78`) | `ap_pinnacle` de la capa `actual` |
| `PC` (respaldo de PSC en la actualización diaria) | mmz4281 | usado poco (el actualizador de la capa «actual» (no publicado):79`) [?] no figura en la lista de notes.txt leída | `ci_pinnacle` de la capa `actual` |
| `MaxH`, `MaxD` y `MaxA` (máximo de mercado, apertura) | mmz4281 | guardado sin uso (`normalizar_football_data.py:95` → `ap_max`; `ml/datos.py:20` lo carga y ningún consumidor lo usa) | `ap_max` en `ml/datos.py` |
| `AvgH`, `AvgD` y `AvgA` (media de mercado, apertura) | mmz4281 | usado poco (`normalizar_football_data.py:95` → `ap_prom`; `backend/api/ml/laplace/entrenamiento.py:294,456` cuando no hay `cuotas`; `repeticion.py:40`) | `ap_prom` en `ml/datos.py:20` |
| `Bb1X2` (Betbrain 1X2) | mmz4281 | no usado | ninguno |
| `BbMxH`, `BbMxD` y `BbMxA` (máximo de Betbrain; alternativa de Max en temporadas 1516 a 1819) | mmz4281 | guardado sin uso (`normalizar_football_data.py:101`, alternativa de `ap_max`) | `ap_max` |
| `BbAvH`, `BbAvD` y `BbAvA` (media de Betbrain; alternativa de Avg en temporadas 1516 a 1819) | mmz4281 | usado poco (`normalizar_football_data.py:101`, alternativa de `ap_prom`) | `ap_prom` |
| `B365CH`, `B365CD` y `B365CA` (casa B365, cierre; sufijo C) | mmz4281, new | usado poco (`normalizar_football_data.py:96,105` → `ci_b365`; `repeticion.py:40`) | `ci_b365_h`, `ci_b365_d`, `ci_b365_a` del CSV canónico |
| `PSCH`, `PSCD` y `PSCA` (casa PS, cierre) | mmz4281, new | usado poco (`normalizar_football_data.py:96,105` → `ci_pinnacle`; `repeticion.py:40`) | `ci_pinnacle_h`, `ci_pinnacle_d`, `ci_pinnacle_a` |
| `MaxCH`, `MaxCD` y `MaxCA` (máximo de cierre) | mmz4281, new | guardado sin uso (`normalizar_football_data.py:97,106` → `ci_max`) | `ci_max` en `ml/datos.py:20` |
| `AvgCH`, `AvgCD` y `AvgCA` (media de cierre) | mmz4281, new | usado poco (`normalizar_football_data.py:97,106` → `ci_prom`; `entrenamiento.py:294,456`; `repeticion.py:40`) [?] notes.txt no los nombra; el código los lee | `ci_prom` en `ml/datos.py:20` |
| `Avg>2.5` y `Avg<2.5` (media de más y menos 2,5 goles, apertura) | mmz4281 | guardado sin uso (`normalizar_football_data.py:109` → `over25_prom`; `ml/datos.py:94` la lee y su comentario dice que el motor no la usa) | `o25` en `ml/datos.py` |
| `BbAv>2.5` y `BbAv<2.5` (media de Betbrain, más y menos 2,5) | mmz4281 | guardado sin uso (`normalizar_football_data.py:109`, alternativa de la fila anterior) | `over25_prom` |
| `AvgC>2.5` y `AvgC<2.5` (media de cierre, más y menos 2,5) | mmz4281 | guardado sin uso (`normalizar_football_data.py:110` → `over25_prom_cierre`; `ml/datos.py:95`) | `o25_cierre` en `ml/datos.py` |
| BbOU, BbMx>2.5, BbMx<2.5, GB>2.5, GB<2.5, B365>2.5, B365<2.5, P>2.5, P<2.5, Max>2.5 y Max<2.5 (otros mercados de más y menos 2,5) | mmz4281 | no usado | ninguno |
| AHh (desde 2019/20), BbAH, BbAHh, BbMxAHH, BbMxAHA, BbAvAHH, BbAvAHA, GBAHH, GBAHA, GBAH, LBAHH, LBAHA, LBAH, B365AHH, B365AHA, B365AH, PAHH, PAHA, MaxAHH, MaxAHA, AvgAHH y AvgAHA (hándicap asiático) | mmz4281 | no usado | ninguno |
| Columnas de new/ que notes.txt no lista: Country, League, Season, Home y Away, y las de cierre PSC*, MaxC* y AvgC* | new | usado siempre (`normalizar_football_data.py:236-239`; cierre en `normalizar_football_data.py:104-107`) [?] nombres no verificados en notes.txt | `pais`, `liga_nombre`, `temporada`, `local`, `visitante` y las `ci_*` del CSV canónico |

## Diferencias documentación ↔ código

- **Uso:** data.php declara uso «for private individuals only, NOT commerical or data training products using automated bots/scrapers/AI» [C~, 2026-12-09]. El código descarga la temporada en curso cada día a las 06:15 Chile (`backend/api/jobs_programados.py:237`; `backend/api/core/config.py:107`, unas 34 descargas) y esos datos alimentan el simulador y el entrenamiento del modelo (`backend/api/ml/datos.py`; `backend/api/ml/laplace/entrenamiento.py`). Esta diferencia la decide quien mantiene el proyecto (ver Licencia).
- **Tiros:** el modelo V1.1 usa los tiros (`ml/datos.py:89-90`; `backend/api/ml/laplace/variables.py:21`; `entrenamiento.py:31`). Las reglas de licencia del repositorio piden una decisión previa antes de meter estos datos al modelo de producción. [?] No se comprobó si esa decisión se tomó.
- **Brasil B:** el actualizador de la capa «actual» (no publicado):114` dice que `new/BRA2.csv` devuelve el archivo de la Serie A, y pide BRA2 a ESPN (`bra.2`). La documentación no lo menciona. [?]
- **Patrones de ruta:** `mmz4281/` y `new/` no aparecen en data.php ni en notes.txt. El código los usa (el actualizador de la capa «actual» (no publicado):208,211`; `descargar_football_data.py:120`).
- **Ritmo de descarga:** el actualizador de la capa «actual» (no publicado):201-212` descarga sin pausa entre archivos (el script diario); `descargar_football_data.py:36,161` pone una pausa de 1,0 s (la carga histórica). La documentación no fija ritmo.
- **Identificación ante el sitio:** `descargar_football_data.py:35` declara «uso personal» en su User-Agent; el actualizador de la capa «actual» (no publicado):200` usa «laplace-actualizador» sin declarar propósito.
- **Cuotas de cierre:** notes.txt advierte que las cuotas no son de un instante exacto. El código las llama «cierre» (`ci_*`).
- **Columnas de new/:** Country, League, Season, Home y Away (`normalizar_football_data.py:12,236-239`) no figuran en notes.txt. [?]

## Licencia

- data.php [C~, 2026-12-09]: «its use is intended for private individuals only, NOT commerical or data training products using automated bots/scrapers/AI.» (la errata «commerical» es del original).
- data.php [C, 2026-11-17]: «My data is free, but for those who need access to more via a subscription API service».
- disclaimer.php [C, 2026-11-17]: solo «Liability Disclaimer», sobre el riesgo de apuestas y la responsabilidad por la información. Sin texto de uso.
- Pie de página [C, 2026-11-17]: «© Football-Data. Liability Disclaimer. All Rights Reserved.»
- notes.txt [C, 2026-11-17]: sin texto de licencia, uso, redistribución ni IA. Reconoce como fuentes XScores, BBC, Flashscore, ESPN Soccer, Bundesliga.de, Gazzetta.it, Football.fr, Betbrain.com, Oddsportal.com y las casas de apuestas [C~].
- **Lo que decide quien mantiene el proyecto:** si el uso actual (descarga diaria automatizada, entrenamiento del modelo y del simulador, uso de tiros) encaja con «particulares» y con «no bots, scrapers ni IA». Este catálogo no concluye jurídicamente.

## Sin verificar

- `example.csv` (https://www.football-data.co.uk/example.csv): 429 el 2026-12-09; no se reintentó. Columnas: no leídas.
- Patrones `mmz4281/` y `new/` como documentación: no aparecen en data.php ni en notes.txt. Cabeceras reales de esos archivos: no leídas.
- notes.txt en texto literal (https://www.football-data.co.uk/notes.txt): el extractor entregó solo un resumen de columnas. Para citarlo, copiar el archivo a mano.
- Páginas nombradas en data.php y no abiertas: downloadm.php, matches.php, all_new_data.php, matches_new_leagues.php, ratings.pdf (https://www.football-data.co.uk/ratings.pdf, ruta supuesta), thestatsapi.php y odds-api.php.
- Cobertura real de cada liga por temporada: no verificada.
- Términos de Betbrain y de Oddsportal, citados como fuentes en notes.txt: no leídos.
- No hay página de términos separada: solo las frases de data.php y el aviso de disclaimer.php. No hay cláusula de atribución, de uso comercial, de almacenamiento ni de caché.
- Fechas de actualización de cada CSV: no medidas sin descargar.
- Columnas PC y las de cierre de new/ (MaxC*, AvgC*): no figuran en la lista de notes.txt leída. [?]
