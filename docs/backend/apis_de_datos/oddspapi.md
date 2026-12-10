# Catálogo: OddsPapi

**Fecha de lectura:** 2026-12-09

**Fuente oficial:** https://oddspapi-v4.mintlify.app/llms.txt (índice de la documentación v4, 25 páginas). Resumen también en https://oddspapi.io/en/docs

**Base:** https://api.oddspapi.io/v4. Autenticación: parámetro de consulta `apiKey` en cada petición (no hay cabecera `Authorization`).

**Plan y límites:**
- Hay un plan gratuito («API key gratuita» en el índice) y planes de pago «pay-as-you-grow». Precios y cuota mensual por plan: SIN VERIFICAR (no hay página de precios en el índice). La cuota del plan se lee en `GET /v4/account` (`request_limit`).
- Cada llamada facturable cuenta como una petición, con o sin datos, incluidas las 4xx y 5xx y el 429 `RATE_LIMITED`. Las rechazadas antes del endpoint (clave inválida, cuota agotada) no cuentan. `/v4/historical-odds` y `/v4/account` no cuentan.
- Mínimo entre llamadas con la misma clave: 0,5 s (`odds`, `fixture`), 1 s (`sports`, `bookmakers`, `markets`, `languages`, `tournaments`, `participants`, `scores`, `account`, `odds-by-tournaments`), 2 s (`fixtures`, `settlements`), 5 s (`historical-odds`, `players`).
- Reinicio: plan gratis a las 00:00 UTC del día 1 de cada mes; planes de pago al renovarse. Las peticiones no usadas no se acumulan. Sin cabeceras de cuota: el tiempo de espera va en el cuerpo (`retryMs`, `retryAfter`).

**Cómo se leyó:**
- Leídas completas (mintlify.app): `llms.txt`, `quickstart`, `errors`, `requests-and-quota`, `get-fixtures`, `get-odds` (sin los campos de nivel superior del partido) y `get-account`.
- Leídas como resumen de WebFetch (oddspapi.io/en/docs): la portada, `get-odds` (con los campos de nivel superior `fixtureId`, `participant1Name`, `startTime`…), `requests-and-quota` y `get-account`. Ese resumen es un extracto de un modelo, no el texto literal.
- No leídas (enlazadas en el índice): `index`, `faq`, `markets`, `data-freshness`, `websocket-api`, `v4-vs-v5`, `get-fixture`, `get-odds-by-tournaments`, `get-historical-odds`, `get-settlements`, `get-scores`, `get-sports`, `get-bookmakers`, `get-tournaments`, `get-participants`, `get-markets`, `get-languages`, `post-account` y `post-refresh-api-key`. Sus campos y parámetros quedan SIN VERIFICAR.
- No existen en el índice: página de precios y página de términos de uso.
- Hay dos hosts de documentación (`oddspapi-v4.mintlify.app` y `oddspapi-v4.mintlify.site`); ninguno es el host de la API.
- Marcas: `[C]` leído en la documentación; `[C~]` ruta, coste o parámetros leídos, respuesta no leída (criterio de este catálogo); `[?]` no comprobado.
- Ninguna petición real a `api.oddspapi.io`. Hoja de origen: `.qa/hechos/doc_oddspapi.md`. La cuenta propia no se consultó.
- Respaldo: ninguno para lo no leído. Lo leído en código se comprobó con Grep y lectura el 2026-12-09 (`backend/api/services/odds_sharp.py`, `source_health.py`, `core/conexiones.py`, `core/config.py`).

## Endpoints

| Endpoint | URL oficial | Fecha | Marca | Parámetros | Campos | Límite y coste | Plan gratis | Clasificación | Destino |
|---|---|---|---|---|---|---|---|---|---|
| account | https://api.oddspapi.io/v4/account | 2026-12-09 | [C] | apiKey (consulta) | api_key; language_code; subscriptions (price, currency, valid_from, valid_until, auto_renew, is_active); bookmakers; sport_ids; websocket_access; request_limit; request_count; rate_limit; last_request | no cuenta como petición; accesible aunque la cuota esté agotada; mínimo 1 s entre llamadas | SIN VERIFICAR (hay plan gratuito; su cuota está en request_limit) | usado poco (sonda diaria, source_health.py:70; prueba manual, core/conexiones.py:112) | estado_fuentes_deportivas (metricas.py:36) vía source_health.py:76; cuota_restante queda siempre vacío porque el código lee cabeceras que OddsPapi no envía (source_health.py:34) |
| fixtures | https://api.oddspapi.io/v4/fixtures | 2026-12-09 | [C] | tournamentId; sportId; participantId; from y to (ISO 8601); language (por defecto en); statusId (0 a 3); hasOdds; bookmakers (slugs separados por comas) | fixtureId; sportId; tournamentId; seasonId; statusId; statusName; hasOdds; startTime; trueStartTime; trueEndTime; updatedAt; participant1Id, participant1Name, participant1ShortName, participant1Abbr (y participant2); sportName; tournamentName; categoryName; externalProviders | 1 petición; mínimo 2 s entre llamadas | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| odds | https://api.oddspapi.io/v4/odds | 2026-12-09 | [C~] | fixtureId (obligatorio); bookmakers (slugs, separados por comas; si se omite, todas); oddsFormat (fractional, decimal, american); language; verbosity | fixtureId; participant1Name; startTime; hasOdds; bookmakerOdds{slug} con markets{id}, outcomes{id}, players{id} y price (decimal), priceAmerican, priceFractional, mainLine, exchangeMeta (ver Campos) | 1 petición; sin filtro por fecha; mínimo 0,5 s entre llamadas | SIN VERIFICAR | no usado (sin llamador en backend/api; odds_sharp.py llama a /v1/odds/, no a esta ruta) | ninguno |
| odds-by-tournaments | https://api.oddspapi.io/v4/odds-by-tournaments | 2026-12-09 | [C~] | bookmaker (por ejemplo pinnacle+30); tournamentIds (hasta 5, separados por comas) | SIN VERIFICAR | cuenta como petición; mínimo 1 s | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| historical-odds | https://api.oddspapi.io/v4/historical-odds | 2026-12-09 | [C~] | bookmakers (máximo 3; más da TOO_MANY_BOOKMAKERS) | SIN VERIFICAR | gratis: no cuenta como petición («always free»); mínimo 5 s | sí (siempre gratis, según la documentación) | no usado (sin llamador en backend/api) | ninguno |
| fixture | https://api.oddspapi.io/v4/fixture | 2026-12-09 | [C~] | SIN VERIFICAR (página get-fixture no leída) | SIN VERIFICAR | cuenta como petición; mínimo 0,5 s | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| sports | https://api.oddspapi.io/v4/sports | 2026-12-09 | [C~] | SIN VERIFICAR | SIN VERIFICAR | cuenta como petición; mínimo 1 s | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| bookmakers | https://api.oddspapi.io/v4/bookmakers | 2026-12-09 | [C~] | SIN VERIFICAR | SIN VERIFICAR | cuenta como petición; mínimo 1 s | SIN VERIFICAR | no usado (sin llamador en backend/api; la lista de casas es la que falta para validar sharp, ver Sin verificar) | ninguno |
| markets | https://api.oddspapi.io/v4/markets | 2026-12-09 | [C~] | SIN VERIFICAR | SIN VERIFICAR | cuenta como petición; mínimo 1 s | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| languages | https://api.oddspapi.io/v4/languages | 2026-12-09 | [C~] | SIN VERIFICAR | SIN VERIFICAR | cuenta como petición; mínimo 1 s | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| tournaments | https://api.oddspapi.io/v4/tournaments | 2026-12-09 | [C~] | SIN VERIFICAR | SIN VERIFICAR | cuenta como petición; mínimo 1 s | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| participants | https://api.oddspapi.io/v4/participants | 2026-12-09 | [C~] | SIN VERIFICAR | SIN VERIFICAR | cuenta como petición; mínimo 1 s | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| scores | https://api.oddspapi.io/v4/scores | 2026-12-09 | [C~] | SIN VERIFICAR | SIN VERIFICAR | cuenta como petición; mínimo 1 s | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| settlements | https://api.oddspapi.io/v4/settlements | 2026-12-09 | [C~] | SIN VERIFICAR | SIN VERIFICAR | cuenta como petición; mínimo 2 s | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| players | https://api.oddspapi.io/v4/players | 2026-12-09 | [C~] | SIN VERIFICAR | SIN VERIFICAR | cuenta como petición; mínimo 5 s | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| post-account | https://oddspapi-v4.mintlify.app/docs/post-account.md (página de la documentación; ruta de la API no leída) | 2026-12-09 | [?] | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| post-refresh-api-key | https://oddspapi-v4.mintlify.app/docs/post-refresh-api-key.md (página de la documentación; ruta de la API no leída) | 2026-12-09 | [?] | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| v1 odds (ruta que usa el código, no documentada) | https://api.oddspapi.io/v1/odds/ | 2026-12-09 | [?] | bookmaker_slug; market=1x2; date_from; date_to; limit=100 (odds_sharp.py:58) | SIN VERIFICAR (el código espera results, home_team, odds o values; ver Campos) | no documentado; el 429 de esta ruta mezcla dos casos (odds_sharp.py:66-67) | SIN VERIFICAR | no usado (sin llamador en producción: obtener_odds_sharp solo lo llaman backend/tests/test_odds_sharp.py y su propia definición en odds_sharp.py:124) | ninguno |

## Campos

| Campo | Endpoint | Clasificación | Destino |
|---|---|---|---|
| request_count y request_limit | account | no usado (source_health.py:34 lee cabeceras; OddsPapi no las envía, y la cuota está en el cuerpo) | ninguno; es el dato que el coordinador necesitaría |
| subscriptions (price, currency, valid_until) | account | no usado | ninguno |
| fixtureId | fixtures; odds | no usado (el código busca por nombre y fecha; no obtiene fixtureId, odds_sharp.py:54-58) | ninguno |
| startTime | fixtures; odds | no usado | ninguno |
| participant1Name y participant2Name | fixtures; odds | no usado (el código compara nombres que no vienen de estos campos, odds_sharp.py:74-75) | ninguno |
| bookmakerOdds{slug}.markets{id}.outcomes{id}.players{id}.price | odds | no usado (la forma que espera el código es otra, odds_sharp.py:82-98) | ninguno |
| results; home_team; home; event.home_team; name (forma supuesta por el código) | v1 odds | no usado (la documentación leída no devuelve estos nombres; no hay llamador en producción) | ninguno |
| odds; values; home; 1; home_win; draw; x; away; 2; away_win (forma supuesta por el código) | v1 odds | no usado (la documentación leída no devuelve estos nombres) | ninguno |

## Diferencias documentación ↔ código

- **Versión y ruta (D1):** `services/odds_sharp.py:25` define `BASE_URL = "https://api.oddspapi.io"` y `:60` llama a `{BASE_URL}/v1/odds/`. La API documentada es `https://api.oddspapi.io/v4` con `GET /v4/odds`. No hay `/v1/` en el índice de 25 páginas.
- **Autenticación (D2):** `odds_sharp.py:55` manda `Authorization: Bearer <clave>`. La documentación usa el parámetro `apiKey` en la consulta y no menciona Bearer.
- **Identificador del partido (D3):** el código busca por nombre de equipo y fecha dentro de una lista (`odds_sharp.py:54-58`). La API exige `fixtureId` en `/v4/odds` y no tiene filtro por fecha. Sin `/v4/fixtures` no hay forma de llegar a las cuotas.
- **Forma de la respuesta (D4):** el código espera una lista de partidos con cuotas planas (`odds_sharp.py:71-98`). La API devuelve un objeto por casa, con mercados y resultados anidados (`bookmakerOdds{slug}`).
- **Errores (D5):** `odds_sharp.py:66-67` trata todo 429 como «Límite de requests alcanzado»; la documentación distingue `RATE_LIMITED` (se reintenta, cuenta como petición) y `REQUEST_LIMIT_EXCEEDED` (cuota del periodo agotada, reintentar no sirve). `odds_sharp.py:68-69` hace `continue` ante cualquier otro código distinto de 200: un 403 `RESTRICTED_ACCESS` (la suscripción no cubre esa casa o deporte) sale como «Partido no encontrado».
- **Cadencia (D6):** `odds_sharp.py:57-60` hace hasta 4 llamadas seguidas (una por casa de `SHARPS_PREFERENCIA`), sin pausa y sin `get_con_reintento_429`. La API pide 0,5 s entre llamadas a `/odds`. Un 429 `RATE_LIMITED` también cuenta como petición. INFERENCIA: el riesgo depende de la latencia real; no se midió.
- **Cuota (D7):** no hay contador en `core/cuotas.py` (Grep del 2026-12-09). `source_health.py:34` lee una cabecera que OddsPapi no envía, así que `cuota_restante` queda siempre vacío. La cuota real está en `/v4/account` (`request_count`, `request_limit`), y el código no la lee.
- **Dato sin fuente (D8):** `odds_sharp.py:133` dice «preserva el límite de 250 req/mes». Ninguna página leída contiene esa cifra; el límite real está en `request_limit` de `/v4/account`.
- **Coincidencia de nombres (D9, por lectura de la lógica, no ejecutado):** `odds_sharp.py:30-38` (`_coincide`) da por buena la coincidencia si la primera palabra de 4 letras o más es igual. «Real Madrid» y «Real Sociedad» coinciden; «Manchester City» y «Manchester United» también. Es un falso positivo que solo importaría si el módulo se conectara.
- **Sin llamador en producción (D10, Grep del 2026-12-09):** `obtener_odds_sharp` (`odds_sharp.py:124`) no tiene ningún llamador en `backend/api`. Solo lo usa `backend/tests/test_odds_sharp.py`. La ruta v1 no se ejecuta en producción.
- **Sonda diaria (lectura de código):** `services/source_health.py:69-74` sí llama a la ruta v4 correcta, `GET /v4/account` con `apiKey` (`:70` y `:73`). Es la única llamada del código que coincide con la documentación, y no cuenta como petición.

## Sin verificar

- Precio y cuota mensual de cada plan. La página de precios no está en el índice. El valor real se lee en `subscriptions[].price` y `request_limit` de la cuenta propia, que no se consultó (no se hizo ninguna petición).
- Licencia y términos de datos (qué se puede publicar, entrenar o revender). No hay página de términos en el índice (`llms.txt`); no se buscó en otro sitio.
- Respuesta de las rutas no leídas: `get-fixture`, `get-odds-by-tournaments`, `get-historical-odds`, `get-settlements`, `get-scores`, `get-sports`, `get-bookmakers`, `get-tournaments`, `get-participants`, `get-markets`, `get-languages`, `post-account`, `post-refresh-api-key`, `markets`, `data-freshness`, `faq`, `websocket-api`, `v4-vs-v5` e `index`.
- Parámetros de `get-fixture` (singular) y de `get-odds-by-tournaments` (el formato de `pinnacle+30` no está explicado en lo leído).
- Campos de nivel superior de `/v4/odds`: salen del resumen de oddspapi.io, no de una lectura literal de la página.
- Lista de slugs de casas válidos (`pinnacle`, `singbet`, `sbobet`, `betfair_exchange` del código) y el ID del mercado 1X2 (`markets.md` no leído).
- Si la ruta `/v1/odds/` sigue existiendo en el servidor. No se probó.
- Contradicción dentro de `get-fixtures`: una regla dice que `sportId` va con `tournamentId`, `participantId` o con `from` y `to` separados menos de 10 días; otra dice que con solo `from` y `to` deben estar a menos de 48 horas. Sin resolver.
- Si el 403 `RESTRICTED_ACCESS` ocurre con las casas que usa el código en la práctica.
- Que el significado del código `REQUEST_LIMIT_EXCEEDED` en el 429 coincida con lo que devuelve la API (solo se leyó el resumen de la página de cuota).
