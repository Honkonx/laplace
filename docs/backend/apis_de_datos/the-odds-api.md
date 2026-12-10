# Catálogo: the-odds-api

**Fecha de lectura:** 2026-12-09

**Fuente oficial:** https://the-odds-api.com/liveapi/guides/v4/ (precios: https://the-odds-api.com/; términos: `terms-and-conditions.html` del mismo sitio)

**Base:** https://api.the-odds-api.com/v4 (IPv6: https://ipv6-api.the-odds-api.com). Autenticación con el parámetro de consulta `apiKey` o con la cabecera `x-api-key`. Compresión opcional con `Accept-Encoding: gzip`.

**Plan y límites:**
- Plan Starter gratis: 500 créditos al mes, la mayoría de las casas (no todas), todos los deportes y tipos de mercado; sin histórico (precios, [C~]).
- Planes de pago (USD al mes): 20K por 30, 100K por 59, 5M por 119 y 15M por 249 (precios, [C~]). Puede haber planes superiores.
- Coste: cuotas = 1 crédito por mercado pedido y región; marcadores 1 o 2 créditos; deportes y eventos 0; histórico 10 créditos por mercado y región, solo en planes de pago. Las respuestas vacías no cuentan (guía, [C~]).
- Errores: 429 corresponde a `EXCEEDED_FREQ_LIMIT`. No hay límite por minuto publicado en las páginas leídas.
- El código de Laplace pide `h2h,totals` en la región `eu`, es decir, 2 créditos por petición (ver Diferencias).

**Cómo se leyó:** la guía v4 en dos lecturas: la primera cubrió 100.000 de sus 102.916 caracteres; la cola no se leyó, por lo que el coste de los mercados históricos de un evento queda sin verificar. Además se leyeron los códigos de error, los mercados, los precios y los términos (última actualización: 31 de agosto de 2026). Respaldo para términos: lectura previa del 2026-11-17 (no versionada). No se hizo ninguna petición a la API.

## Endpoints

Clasificación: *usado siempre* = en el camino de producción; *usado poco* = solo en pruebas, verificación manual o respaldos; *guardado sin uso* = se lee o se guarda y ningún consumidor del motor lo usa; *descartado al guardar* = se lee y se tira; *no usado* = ni se lee en el código.

| Endpoint | URL oficial | Fecha | Marca | Parámetros | Campos | Límite y coste | Plan gratis | Clasificación | Destino |
|---|---|---|---|---|---|---|---|---|---|
| Deportes: `GET /v4/sports/` | https://api.the-odds-api.com/v4/sports/ | 2026-12-09 | [C~] | `apiKey`; `all` (true incluye los deportes fuera de temporada) | lista de deportes y claves (no leída) | 0 créditos («does not count against the usage quota»); devuelve las cabeceras de cuota igual | sí | usado poco (prueba del panel de conexiones, `backend/api/core/conexiones.py:107-110`) | ninguno (solo se lee `x-requests-remaining` de la respuesta, `conexiones.py:109`) |
| Cuotas por liga: `GET /v4/sports/{sport}/odds/` | https://api.the-odds-api.com/v4/sports/{sport}/odds/ | 2026-12-09 | [C~] | `apiKey`, `regions` (`eu` en el código), `markets` (`h2h,totals` en el código), `oddsFormat` (`decimal`), `commenceTimeFrom` y `commenceTimeTo` (ISO 8601), `dateFormat`, `bookmakers`, `eventIds`, `includeLinks`, `includeSids`, `includeBetLimits`, `includeRotationNumbers` | lista de eventos con bookmakers[].markets[].outcomes[] (ver Campos) | 1 crédito por mercado pedido y región; el código pide 2 (`backend/api/services/odds_fetch.py:112-114,192`); reserva de 20 créditos (`odds_fetch.py:42,178`) | sí (500 créditos al mes, precios) | usado siempre (`backend/api/services/odds_fetch.py:187-198`; llamado por el refresco `refresco_cuotas.py:96` vía `odds_fetch.py:333`, y por el análisis: `analisis_completo_enriquecimiento.py:100` → `obtener_odds_partido` (`odds_fetch.py:458`) → `_cascada_odds` (`:473`) → `_the_odds_api` (`:304`, llamada en `:485`) → `odds_fetch.py:319`) | caché `odds` por liga y por partido con TTL dinámico (`odds_fetch.py:211-213`); contador `consumo:the_odds_api:{día}` con TTL de 48 h (`odds_fetch.py:137-157`) |
| Marcadores: `GET /v4/sports/{sport}/scores/` | https://api.the-odds-api.com/v4/sports/{sport}/scores/ | 2026-12-09 | [C~] | `daysFrom` (de 1 a 3), `dateFormat`, `eventIds` | no leídos en la guía | 2 créditos con `daysFrom` (partidos completados); 1 sin él | [?] no verificado | no usado (sin coincidencias en `backend/api`) | ninguno |
| Eventos: `GET /v4/sports/{sport}/events` | https://api.the-odds-api.com/v4/sports/{sport}/events | 2026-12-09 | [C~] | `dateFormat`, `eventIds`, `commenceTimeFrom`, `commenceTimeTo`, `includeRotationNumbers` | lista de eventos (no leída) | 0 créditos | [?] no verificado | no usado | ninguno |
| Cuotas de un evento: `GET /v4/sports/{sport}/events/{eventId}/odds` | https://api.the-odds-api.com/v4/sports/{sport}/events/{eventId}/odds | 2026-12-09 | [C~] | igual que las cuotas por liga, más `includeMultipliers` (solo DFS de EE. UU.; por defecto false) | igual que las cuotas por liga | mercados devueltos únicos por regiones (según la guía) | [?] no verificado | no usado | ninguno |
| Mercados de un evento: `GET /v4/sports/{sport}/events/{eventId}/markets` | https://api.the-odds-api.com/v4/sports/{sport}/events/{eventId}/markets | 2026-12-09 | [C~] | `regions`, `bookmakers`, `dateFormat` | mercados disponibles (no leídos) | 1 crédito | [?] no verificado | no usado | ninguno |
| Participantes: `GET /v4/sports/{sport}/participants` | https://api.the-odds-api.com/v4/sports/{sport}/participants | 2026-12-09 | [C~] | ninguno además de `sport` y `apiKey` | participantes (no leídos) | 1 crédito | [?] no verificado | no usado | ninguno |
| Cuotas históricas: `GET /v4/historical/sports/{sport}/odds` | https://api.the-odds-api.com/v4/historical/sports/{sport}/odds | 2026-12-09 | [C~] | igual que las cuotas por liga, más `date` (obligatorio) | igual que las cuotas por liga | 10 créditos por región y por mercado (`10 × mercados × regiones`) | no (solo planes de pago, [C~]) | no usado | ninguno |
| Eventos históricos: `GET /v4/historical/sports/{sport}/events` | https://api.the-odds-api.com/v4/historical/sports/{sport}/events | 2026-12-09 | [C~] | `date`, `dateFormat`, `eventIds`, `commenceTimeFrom`, `commenceTimeTo`, `includeRotationNumbers` | lista de eventos históricos (no leída) | 1 crédito; 0 si no hay eventos (guía) | no (solo planes de pago, [C~]) | no usado | ninguno |
| Cuotas históricas de un evento: `GET /v4/historical/sports/{sport}/events/{eventId}/odds` | https://api.the-odds-api.com/v4/historical/sports/{sport}/events/{eventId}/odds | 2026-12-09 | [C~] | igual que las cuotas de un evento, más `date` | igual que las cuotas de un evento | 10 créditos por mercado devuelto y región | no (solo planes de pago, [C~]) | no usado | ninguno |
| Mercados históricos de un evento: `GET /v4/historical/sports/{sport}/events/{eventId}/markets` | https://api.the-odds-api.com/v4/historical/sports/{sport}/events/{eventId}/markets | 2026-12-09 | [?] | `regions`, `bookmakers`, `dateFormat`, `date` | no leído | no leído (la cola de la guía no se cubrió) | no (solo planes de pago, [C~]) | no usado | ninguno |

## Campos

| Campo | Endpoint | Clasificación | Destino |
|---|---|---|---|
| home_team y away_team (nombres de los equipos) | sports/{sport}/odds | usado siempre (`backend/api/services/odds_fetch.py:219-220` y `:229`) | comparación con los equipos del partido (`_coincide_equipos`); no se guarda aparte |
| commence_time (inicio del evento) | sports/{sport}/odds | no usado (ninguna línea de `backend/api` lo lee; la ventana usa la hora de Laplace, `odds_fetch.py:184-185`) | ninguno |
| sport_key y sport_title | sports/{sport}/odds | no usado (la clave de deporte sale de `backend/api/services/ligas.py`) | ninguno |
| bookmakers[].title (nombre de la casa) | sports/{sport}/odds | usado siempre (`odds_fetch.py:241`) | campo `casa` de la tripleta por casa (`odds_fetch.py:240-243`) |
| bookmakers[].key (clave de la casa) | sports/{sport}/odds | usado poco (solo si falta `title`, `odds_fetch.py:241`) | campo `casa` de respaldo |
| bookmakers[].last_update | sports/{sport}/odds | usado poco (`odds_fetch.py:243`, respaldo de markets[].last_update) | campo `actualizada` de la tripleta |
| bookmakers[].markets[].key = h2h | sports/{sport}/odds | usado siempre (`odds_fetch.py:232`) | filtro del mercado 1X2; no se guarda |
| bookmakers[].markets[].key = totals | sports/{sport}/odds | no usado (se pide en `odds_fetch.py:192` y cuesta créditos, pero ninguna línea lo lee) | ninguno |
| markets[].last_update | sports/{sport}/odds | usado poco (`odds_fetch.py:243`) | campo `actualizada` de la tripleta |
| markets[].outcomes[].name (local, Draw o visitante) | sports/{sport}/odds | usado siempre (`odds_fetch.py:236-238`) | asigna el precio al local, al empate o al visitante |
| markets[].outcomes[].price (cuota decimal) | sports/{sport}/odds | usado siempre (`odds_fetch.py:236-238`) | campos `local`, `empate` y `visit` de la tripleta, guardados en la caché `odds` |
| markets[].outcomes[].point (línea de totals) | sports/{sport}/odds | no usado (ninguna línea de `backend/api` lo lee) | ninguno |
| scores y completed (marcadores) | scores | no usado (ninguna línea de `backend/api` los lee) | ninguno |
| Cabecera x-requests-remaining | todas las respuestas | usado siempre (`odds_fetch.py:208`) | `restante_api` en el contador `consumo:the_odds_api:{día}` (`odds_fetch.py:155`), TTL 48 h |
| Cabecera x-requests-used | todas las respuestas | usado poco (`backend/api/services/ops_senales.py:71-72`, solo si falta el límite) | límite calculado en el monitor de cuotas |
| Cabecera x-requests-last | todas las respuestas | no usado (ninguna línea de `backend/api` la lee; `odds_fetch.py:154` suma 2 fijo) | ninguno |
| Cuerpo de error (código y mensaje en JSON) | todas las respuestas | descartado al guardar (solo se registran el tipo de excepción y el código HTTP, `odds_fetch.py:205-206`) | ninguno |

## Diferencias documentación ↔ código

- **Coste de las cuotas:** la guía dice 1 crédito por mercado pedido y región. El código pide `h2h,totals` en `eu` (`backend/api/services/odds_fetch.py:191-192`), es decir 2 créditos por petición, y lee solo `h2h` (`odds_fetch.py:232`). Ninguna línea de `backend/api` lee `totals`. La constante `CREDITOS_POR_PETICION_THE_ODDS = 2` (`odds_fetch.py:114`) coincide con la fórmula, pero no mide el coste real.
- **Contador:** `_registrar_consumo_odds` suma 2 créditos fijos por petición (`odds_fetch.py:154`) y no usa `x-requests-last`. La guía dice que las respuestas vacías no cuentan, pero el contador registra toda respuesta 200 (`odds_fetch.py:199-208`), así que sobrestima cuando la respuesta viene vacía.
- **Autenticación:** la guía permite la cabecera `x-api-key`. El código envía la clave en la consulta (`odds_fetch.py:190`, `backend/api/services/source_health.py:64`, `backend/api/core/conexiones.py:109`). Se evita el log de la URL (`odds_fetch.py:202-204`), pero la clave viaja en cada URL.
- **Errores:** solo `EXCEEDED_FREQ_LIMIT` tiene código HTTP en la guía (429). `OUT_OF_USAGE_CREDITS` no lo tiene. El código trata cualquier error como fallo y devuelve `None` (`odds_fetch.py:201-207`). Distinguir «sin créditos» de otro error solo es posible por `x-requests-remaining` (`odds_fetch.py:176-183`).
- **Presupuesto:** con 500 créditos al mes y 2 créditos por petición hay 250 peticiones al mes. El tope diario por defecto es de 8 peticiones (`backend/api/core/cuotas.py:38`), o 16 créditos al día, y la reserva de 20 créditos (`odds_fetch.py:42`) frena el consumo al final del mes. Cálculo a mano con las cifras de la guía y del código; no hay medición real.
- **Claves de deporte:** `backend/api/services/ligas.py` define 39 claves distintas de The Odds API en `odds=` (por ejemplo `soccer_epl`, `soccer_spain_la_liga`, `soccer_germany_bundesliga`, `soccer_uefa_champs_league`). La guía no publica la lista completa en las páginas leídas. Verificar con `GET /v4/sports/` (gratis, sin cuota). [?]
- **Mercado totals en fútbol:** la guía dice que spreads y totals están «mainly available for US sports and bookmakers». La página de fútbol no dice si `totals` está disponible en `eu`. [?] Verificar con una respuesta real.
- **Campos leídos:** la guía no describe el formato de respuesta de cuotas en las páginas leídas. El código lee además `home_team`, `away_team`, `bookmakers[].title`, `bookmakers[].key` y `last_update` (`odds_fetch.py:219-243`), no solo `outcomes`.
- **Histórico:** la guía dice que es solo de pago. El código no lo usa (sin coincidencias en `backend/api`). Coherente.
- **Cabeceras:** la guía documenta `x-requests-remaining`, `x-requests-used` y `x-requests-last`. El código usa las dos primeras (`odds_fetch.py:208`, `ops_senales.py:71-72`) y no usa la tercera.
- **Mercados de fútbol:** la guía lista para fútbol `draw_no_bet`, `btts`, `correct_score`, `double_chance`, córners, tarjetas y props de jugador (estos últimos solo para casas de EE. UU.). El código no pide ninguno de estos mercados.

## Licencia

Texto del sitio leído como extracto del extractor de WebFetch (`terms-and-conditions.html`, «Last updated: 31 August 2026»). Antes de citar una cláusula en una decisión, copiar la frase a mano.

- Uso comercial [C~]: «including commercial use, provided our data is not the primary product being sold or redistributed.»
- Mostrar en interfaz [C~]: «Displaying our data in a UI, website, or mobile app, including for commercial use».
- Reventa o redistribución [C~]: «Do not resell, repackage, or redistribute our data as a standalone data product.» y «don't resell our data as your own API or data source.»
- Entrenamiento [C~]: «Using our data to train statistical and machine learning models». La lectura del 2026-11-17 lo recogió como uso permitido; el extracto de hoy no trae el contexto completo.
- Atribución [C~]: «Attribution to The Odds API is not required, but is always appreciated.»
- Almacenamiento [C~]: «Storing our data and retaining it indefinitely».
- Revocación [S, lectura del 2026-11-17]: el acceso puede revocarse si se sospecha reventa como servicio de datos.
- No hay cláusula de IA separada [C, lectura del 2026-11-17].
- **Lo que decide quien mantiene el proyecto:** si el uso actual (las cuotas alimentan el pronóstico y se muestran en la web y en Telegram, y además entrenan el modelo) encaja con que los datos no sean el producto principal, y si se acepta almacenarlos sin plazo. La atribución es opcional. Este catálogo no concluye jurídicamente.

## Sin verificar

- Lista completa de deportes y claves (`GET /v4/sports/`, gratis): no leída; no se hizo la petición. Ver https://the-odds-api.com/liveapi/guides/v4/.
- Lista de casas por región y su cobertura de totals en fútbol: no leídas.
- Coste de los mercados históricos de un evento: la cola de la guía (caracteres 100.000 a 102.916) no se cubrió.
- Formato JSON de respuesta de cuotas y marcadores (`id`, `sport_key`, `commence_time`, `scores`, `completed`, etc.): la página de ejemplos remite a la guía y esta la trunca. No verificado en la documentación leída.
- Cuerpo de los errores (texto exacto del JSON de error): la guía da descripciones, no el formato.
- Límite por minuto o por segundo del plan gratis: no publicado en las páginas leídas.
- Fecha de renovación mensual de los créditos: no leída.
- Código HTTP de `OUT_OF_USAGE_CREDITS` y de los errores de parámetros: no publicado en la guía.
- Términos completos: leídos como extracto; la frase sobre entrenamiento de modelos necesita copia literal.
- OpenAPI, SDK o Postman: no consultados. Las páginas leídas no dieron 403.
