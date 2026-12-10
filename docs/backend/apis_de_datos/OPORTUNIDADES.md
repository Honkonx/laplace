# Oportunidades: lo que dan las APIs y hoy no se usa (o se usa poco)

**Fecha:** 2026-12-09 · **Base:** los catálogos de esta carpeta y el código de `backend/api` leído en esta ronda.

Cada tabla va ordenada por impacto esperado. «Estado» dice qué se hizo en esta ronda: **hecho** (con prueba en `backend/tests/test_datos_apis_correcciones.py`), **propuesta** (nivel 3: cambia lo que entra al consenso y espera medición walk-forward y aprobación, `evidencia-historica-antes-de-promover.md`), **sombra** (entra al laboratorio sin tocar el consenso, pendiente de implementar) o **decisión del autor**. Las cifras de impacto son una estimación de uso, no una medición.

## api-football

| Dato | Uso posible | Cuota | Riesgo | Esfuerzo | Estado |
|---|---|---|---|---|---|
| `predictions`: tramos de minutos de goles, over/under por equipo, rachas, `last_5`, penaltis, `advice` (365 campos, ya guardados enteros en `pronosticos_experimentales`) | variables nuevas para el laboratorio (goles tardíos, tendencia a más de 2,5) y contraste en el agente | 0 extra: ya se paga la llamada | bajo (solo sombra) | M | sombra: leer lo ya guardado, sin llamar a nada nuevo |
| `fixtures/lineups` y `injuries` | alineaciones y bajas antes del partido: la variable que más mueve un pronóstico de último momento | 1 petición por partido; con 100 diarias solo cabe para los partidos candidatos de la ventana | medio: cuota ajustada y forma de datos sin muestra real | M | propuesta; antes lo cubre el muestreador |
| `fixtures/statistics` y `fixtures/events` de partidos terminados | xG/tiros reales y eventos para evaluar al modelo y alimentar el histórico propio sin football-data.co.uk | 1 por partido terminado | bajo | M | propuesta |
| `fixtures/headtohead` sin `last` (corregido) | el H2H de los Top Picks deja de salir vacío con el plan gratis | 1 por cruce, caché 168 h | bajo | S | hecho (H1, H4) |
| `fixtures?ids=` (rechazado por el plan gratis) | resultados en lote | hasta 10 consultas `id` por corrida | bajo | S | hecho (H2): respaldo por `id` con tope |
| Cabeceras `x-ratelimit-*` por minuto | evitar el 429 por minuto en `top_picks`, `resultados` y `simulador_liga`, que no pasan por el limitador | 0 | bajo | S | hecho en `top_picks` (reintento ante 429); `resultados` y `simulador_liga` siguen sin limitador |
| `standings` con `description` y `form` | zona de ascenso y descenso, forma real por equipo para cuando football-data.org no trae `form` | 1 por liga y día | bajo | S | propuesta (ver DA-6) |
| `odds` de más casas y mercados (over/under, hándicap) | segunda fuente de totales sin pagar créditos de The Odds API | 1 por partido | medio | M | sombra |

## football-data.org

| Dato | Uso posible | Cuota | Riesgo | Esfuerzo | Estado |
|---|---|---|---|---|---|
| `standings[].form` (llega `null` en 9 de 9 cargas guardadas) | la forma real hay que sacarla de la tabla propia (`tabla_propia.py`), hoy solo se usa si esta fuente falla | 0 | medio: cambia una entrada del análisis | M | propuesta de nivel 3 (DA-6): medir con walk-forward |
| `matches` de la competición con marcador y estado | histórico de la temporada en curso sin gastar api-football | 1 por competición y día; 10/min | bajo | M | propuesta |
| `scorers` | goleadores como contexto para el agente y la web | 1 por competición y día | bajo | S | propuesta |
| `teams` (`crest`, `shortName`, `tla`, `venue`) | logos y nombres cortos coherentes entre fuentes | 1 por competición, caché larga | bajo | S | propuesta |
| Cabecera `X-RequestsAvailable` | medir la cuota real, hoy no se anota | 0 | bajo | S | propuesta |
| `standings` sin `season` en la URL | una sola clave de caché (`current`) y no dos para la misma respuesta | ahorra una petición cuando difieren | bajo | S | propuesta (H6) |

## football-data.co.uk

| Dato | Uso posible | Cuota | Riesgo | Esfuerzo | Estado |
|---|---|---|---|---|---|
| Tiros y tiros a puerta (`HS AS HST AST`) | módulo `goles_tiros` en sombra | 0 (descarga gratuita) | **alto: licencia** (uso para particulares, sin bots ni entrenamiento con IA) | S | decisión del autor (DA-9): usar, sustituir por api-football `fixtures/statistics` o retirar |
| Córners, tarjetas y árbitro (`HC AC HY AY HR AR Referee`) | variables de mercados de córners y tarjetas para el laboratorio | 0 | alto: misma licencia | M | decisión del autor (DA-9) |
| Cuotas de apertura y de cierre de varias casas (`B365 PS Max Avg`) y over/under 2,5 | referencia de cierre para medir si el modelo bate al mercado (CLV) | 0 | alto: misma licencia | M | decisión del autor (DA-9) |
| Descarga sin pausa en el actualizador de la capa «actual» (no publicado):201-212` (≈ 34 archivos) | cortesía con el servidor: una pausa entre descargas como en `descargar_football_data.py:161` | 0 | bajo | S | hecho: 1 s entre descargas (`PAUSA_ENTRE_DESCARGAS_S`) |

## livescore6

| Dato | Uso posible | Cuota | Riesgo | Esfuerzo | Estado |
|---|---|---|---|---|---|
| `Eps` (estado) y `Tr1`/`Tr2` (marcador) en la cascada | partido en juego, aplazado o cancelado visible desde la primera consulta | 0 extra: la misma petición ya los trae | bajo | S | hecho (H8, DA-11): estado real; el marcador sigue en el colector |
| Hora `Esd` en UTC+7 | hora de Chile exacta y sin `00:00` falso | 0 | bajo | S | hecho (H8) |
| Caché negativa de una fecha sin partidos | no volver a pagar la petición en cada consulta pública | ahorro: hasta una llamada por consulta | bajo | S | propuesta |
| Endpoints de detalle (alineaciones, incidentes, estadísticas) | tiros y eventos en vivo | cobra cada llamada | alto: documentación no leída | L | sin verificar (el autor puede pegar sus pestañas Endpoints y Pricing de RapidAPI) |
| Contar la cascada y la sonda en el tope diario del colector | un solo presupuesto de LiveScore | 0 | bajo | S | propuesta |

## bsd

| Dato | Uso posible | Cuota | Riesgo | Esfuerzo | Estado |
|---|---|---|---|---|---|
| `/events/{id}/availability/` (lesionados) | lo que la conexión promete y ninguna línea lee | 1 por partido; plan gratis de 7.500 diarias según su documentación | bajo | M | propuesta tras el muestreo |
| Cuotas de BSD (`home_win/draw/away_win`) que `enriquecer_bsd` pide y descarta | mercado de respaldo cuando The Odds API no da cuota | 0 extra | medio: calidad desconocida | S | hecho a medias: el análisis ya no las pide (`con_cuotas=False`); usarlas como respaldo sigue siendo decisión (DA-15) |
| `confidence` de `predictions` | hoy se supone en escala 0–1 y se acota a [10, 90]; si llega 0–100 todo sale en 90 | 0 | medio | S | verificar con el muestreo |
| Paginación (`next`, `count`) | un día con más de 200 eventos pierde partidos sin aviso | 0 | medio | S | hecho: sigue `next` hasta 4 páginas |
| Día en UTC en `date_from/date_to` | convertir el día de Chile a UTC para no perder los partidos de 21:00 a 24:00 | 0 | medio | S | propuesta; comprobar con un partido conocido |
| Cabeceras `RateLimit` y 429 `taster_exhausted` | contar la cuota que hoy no se cuenta | 0 | bajo | S | hecho: `RateLimit` y `RateLimit-Policy` anotadas; el 429 ya pasaba por el reintento |
| Licencia v4.0 (permite entrenar modelos y vender salidas derivadas) | única fuente cuya licencia cubre el uso en el modelo | 0 | bajo | S | informativo |

## the-odds-api

| Dato | Uso posible | Cuota | Riesgo | Esfuerzo | Estado |
|---|---|---|---|---|---|
| `totals` (línea y precios más/menos), pagado en cada petición y no leído | goles esperados implícitos de 1X2 más totales: señal gratuita de goles por equipo | 0 extra: ya son 2 créditos por llamada | medio: nuevo insumo | M | sombra (DA-13); si no aporta, pedir solo `h2h` baja el gasto a la mitad |
| `last_update` por casa y mercado | frescura de cada cuota y descarte de cuotas viejas | 0 | bajo | S | hecho (DA-14): `odds_actualizada` |
| Dispersión entre casas | calidad del mercado y señal de desacuerdo | 0 | bajo | S | hecho (DA-14): `odds_dispersion`, solo informativa |
| Respuestas vacías que no gastan créditos pero el contador cuenta | contador de consumo exacto | 0 | bajo | S | propuesta |
| Cabecera `x-api-key` en lugar de la clave en la URL | la clave no queda en registros de acceso ni en trazas | 0 | bajo | S | propuesta |
| Tope diario por defecto de 8 llamadas (16 créditos) frente a 500 al mes | el tope mensual ya existe: se deja de consultar con `RESERVA_CREDITOS_THE_ODDS` (20) créditos restantes, leídos de `x-requests-remaining` (`odds_fetch.py`) | 0 | bajo | S | ya cubierto; corregido en esta ronda (la fila anterior decía que faltaba) |

## oddspapi

| Dato | Uso posible | Cuota | Riesgo | Esfuerzo | Estado |
|---|---|---|---|---|---|
| Todo el módulo `odds_sharp.py` (Pinnacle y casas sharp, overround, `value_pick`) | referencia de mercado «sharp» para medir al modelo | plan gratis con reinicio mensual; cifra sin verificar | medio: el código apunta a `/v1/odds/` con Bearer y la documentación es `/v4/odds` con `apiKey` y `fixtureId` | M | decisión del autor (DA-15): conectar (reescribir el cliente) o retirar |
| `/v4/account` (`request_limit`, `request_count`) | cuota real de la fuente | 1 por consulta | bajo | S | propuesta: la sonda diaria lo usa ya, pero no lee ese cuerpo |

## Cómo organizar mejor los datos y gastar menos peticiones

| Dato | Uso posible | Cuota | Riesgo | Esfuerzo | Estado |
|---|---|---|---|---|---|
| Guardar siempre la respuesta cruda de lo que ya se paga (`stats_cache` con tipo y TTL) y leer de ahí | un análisis nuevo reutiliza lo pedido por otro; hoy las cuotas ya se guardan enteras (`totals` y `last_update` incluidos) | −peticiones repetidas | bajo | S | ya ocurre para The Odds API y api-football `predictions`; extender a `standings` de api-football |
| Una clave de caché por forma de dato (`h2h:` normalizada, `h2h_api:` cruda) | evita que dos módulos pisen la misma clave | 0 | bajo | S | hecho (H4) |
| Tablas propias para tramos de minutos, over/under por equipo, rachas, formaciones y `last_5` | consulta rápida y medible por el laboratorio sin releer JSON | 0 | medio: migración con respaldo previo | M | propuesta (DA-8); ningún dato nuevo cambia el consenso |
| `partidos_dia.apifootball_fixture_id` llenado al resolver el id | el ciclo del agente y el verificador saben qué id es de api-football sin adivinar | 0 | bajo | S | hecho (H3, H7) |
| Un solo día de cuota (el de Chile) para todos los contadores | los topes no se superan entre las 21:00 y las 24:00 | 0 | bajo | S | hecho (H10) |
| Una sola regla de «hoy en Chile» con su horario de verano | fechas correctas en `partidos_dia` y Top Picks | 0 | bajo | S | hecho (H9) |
| Caché negativa (fecha sin partidos) en LiveScore, BSD y api-football | no repetir peticiones que ya se sabe que vienen vacías | −peticiones | bajo | S | propuesta |

## Lo que mostraron las muestras reales (2026-12-09)
- **BSD `predictions`:** cada pronóstico trae `markets.match_result` (`prob_home`, `prob_draw`, `prob_away` en porcentaje y `predicted`), `expected_goals`, `over_under` (líneas 1,5, 2,5 y 3,5), `btts` y `corners`. El código leía `outcome` y `confidence`, que no existen: se corrigió y ahora se guardan también los goles esperados y las probabilidades de goles, solo como dato informativo.
- **BSD `events/{id}/odds/`:** antes del día del partido todas las cuotas vienen `null` y se renuevan cada 4 horas; confirma que el análisis no debe pedirlas con tanta antelación.
- **The Odds API `totals`:** llega en la misma respuesta (25 casas en un evento), con líneas distintas por casa (2,5 y 2,75). Se lee solo la línea 2,5 como `over25_mercado`; cuesta 2 créditos por petición con `h2h,totals`.
- **OddsPapi:** responde en `/v4/` (`account`, `sports`, `bookmakers`); el módulo del proyecto apunta a `/v1/odds` y no tiene llamadores, así que no se conecta sin reescribirlo.
- **football-data.org `standings`:** `form` viene `null` (Premier League, jornada 15); la forma reciente hay que calcularla con resultados propios.
- **`/account` de OddsPapi devuelve la clave y el correo de la cuenta:** el muestreador los redacta y nunca los guarda.
