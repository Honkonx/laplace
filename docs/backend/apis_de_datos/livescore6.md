# Catálogo: LiveScore6

**Fecha de lectura:** 2026-12-09

**Fuente oficial:** https://rapidapi.com/apidojo/api/livescore6 (página de RapidAPI; no se pudo leer su contenido)

**Base:** https://livescore6.p.rapidapi.com (host de RapidAPI). Autenticación según el código, no según la documentación: cabeceras `x-rapidapi-key` y `x-rapidapi-host`.

**Plan y límites:**
- Planes, precios y cuota por plan: SIN VERIFICAR. La página de RapidAPI se mostró vacía al lector automático.
- Coste: el código supone que cada llamada cobra (`backend/api/core/conexiones.py:94-96`). Es un supuesto del proyecto, no un dato del proveedor.
- Tope interno de Laplace, no del proveedor: 8 peticiones al día entre colector y verificador (`backend/api/core/cuotas.py:41`) y 3 fechas por corrida del verificador (`core/cuotas.py:42`).
- Cuota restante: el código lee la cabecera `x-ratelimit-requests-remaining` (`backend/api/services/colector_resultados.py:254`). El proveedor no la documenta en lo leído.

**Cómo se leyó:**
- Documentación oficial: NO leída. Intentos del 2026-12-09: `rapidapi.com/apidojo/api/livescore6` y sus pestañas `/pricing` y `/playground` devuelven solo la cabecera «API Hub» (contenido generado con JavaScript). La copia de `web.archive.org` la rechazó WebFetch. La búsqueda web y en GitHub no dio documentación de LiveScore6. Hoja de origen: `.qa/hechos/doc_livescore6.md` §0.
- Respaldo: lo que el código asume, con `archivo:línea` comprobados con Grep y lectura el 2026-12-09. La hoja previa `.qa/hechos/proveedores.md` §5 (2026-11-17) llegó a la misma conclusión.
- Marcas: todas `[?]`, porque ninguna fila tiene lectura oficial. Las líneas de la hoja de origen se corrigieron contra el código (por ejemplo, la cabecera de cuota está en `colector_resultados.py:254`, no en `:280`).
- Para cerrar el catálogo: el autor puede pegar desde su cuenta de RapidAPI las pestañas Endpoints y Pricing, y un ejemplo de respuesta de `list-by-date` (sin claves).

## Endpoints

| Endpoint | URL oficial | Fecha | Marca | Parámetros | Campos | Límite y coste | Plan gratis | Clasificación | Destino |
|---|---|---|---|---|---|---|---|---|---|
| matches/v2/list-by-date | https://livescore6.p.rapidapi.com/matches/v2/list-by-date | 2026-12-09 | [?] | Category=soccer; Date=YYYYMMDD (una fecha por petición; zona horaria del parámetro SIN VERIFICAR) | Stages; Snm; Cnm; Img, Logo, CompImg, badgeUrl; Events; Eid; Eps; T1 y T2 (Nm, Img); Tr1 y Tr2; Esd (ver Campos) | una petición por fecha; el código supone que cobra por llamada (core/conexiones.py:94-96); tope interno de 8 al día (core/cuotas.py:41) | SIN VERIFICAR | usado siempre (primera fuente de la cascada, gateway_cascada.py:77; colector, colector_resultados.py:244-255; verificador, verificacion.py:155) | tabla partidos_dia (sin TTL; la cascada no vuelve a pedir un día que ya tiene filas, gateway_fuentes.py:85-89) y resultados_partidos (solo terminados de ligas con modelo, colector_resultados.py:282) |
| matches/v2/list-live | https://livescore6.p.rapidapi.com/matches/v2/list-live (supuesta; no confirmada) | 2026-12-09 | [?] | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| matches/v2/get-info | https://livescore6.p.rapidapi.com/matches/v2/get-info (supuesta; no confirmada) | 2026-12-09 | [?] | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| matches/v2/get-statistics | https://livescore6.p.rapidapi.com/matches/v2/get-statistics (supuesta; no confirmada) | 2026-12-09 | [?] | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| matches/v2/get-lineups | https://livescore6.p.rapidapi.com/matches/v2/get-lineups (supuesta; no confirmada) | 2026-12-09 | [?] | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| matches/v2/get-incidents | https://livescore6.p.rapidapi.com/matches/v2/get-incidents (supuesta; no confirmada) | 2026-12-09 | [?] | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |
| leagues/v2/… | https://livescore6.p.rapidapi.com/leagues/v2/ (patrón del encargo; ruta concreta no confirmada) | 2026-12-09 | [?] | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | SIN VERIFICAR | no usado (sin llamador en backend/api) | ninguno |

## Campos

| Campo | Endpoint | Clasificación | Destino |
|---|---|---|---|
| Stages | matches/v2/list-by-date | usado siempre (gateway_fuentes.py:123; colector_resultados.py:255) | lista de competiciones en memoria; cada evento pasa a partidos_dia |
| Snm | matches/v2/list-by-date | usado siempre (colector_resultados.py:108; gateway_cascada.py:102) | partidos_dia.liga_nombre y slug de liga (ligas_ident.slug_competicion) |
| CompN | matches/v2/list-by-date | usado poco (respaldo de Snm en bot/ligas.py:47, analisis_completo.py:79 y agent_tools_puras.py:92) | nombre de liga en el bot y en el agente; no se guarda en partidos_dia |
| Cnm | matches/v2/list-by-date | usado siempre (colector_resultados.py:126; gateway_cascada.py:103; bot/ligas.py:63) | partidos_dia.liga_pais y slug de liga |
| Img, Logo, CompImg, badgeUrl | matches/v2/list-by-date | usado siempre (colector_resultados.py:109; gateway_cascada.py:105; se usa el primero que venga) | partidos_dia.liga_logo (gateway_fuentes.py:59-65 normaliza la URL) |
| Events | matches/v2/list-by-date | usado siempre (gateway_fuentes.py:125; colector_resultados.py:110; gateway_cascada.py:106) | lista de partidos; cada uno pasa a partidos_dia |
| Eid | matches/v2/list-by-date | usado siempre (colector_resultados.py:111; gateway_cascada.py:107) | partidos_dia.match_id y resultados_partidos.fixture_id |
| Eps | matches/v2/list-by-date | usado siempre (colector_resultados.py:120; gateway_cascada.py:126; verificacion.py:170) | estado normalizado por core/estados.py:10 (FT pasa a finished) y guardado en partidos_dia.status |
| T1 (Nm, Img) | matches/v2/list-by-date | usado siempre (colector_resultados.py:112 y :131; gateway_cascada.py:120 y :124) | partidos_dia.local y partidos_dia.logo_local |
| T2 (Nm, Img) | matches/v2/list-by-date | usado siempre (colector_resultados.py:113 y :132; gateway_cascada.py:121 y :125) | partidos_dia.visitante y partidos_dia.logo_visitante |
| Tr1 y Tr2 | matches/v2/list-by-date | usado siempre (colector_resultados.py:121; `_gol` en :91 rechaza fuera de 0 a 20, MAX_GOLES_CREIBLE en :60) | partidos_dia.goles_local y goles_visitante; resultados_partidos.goles_local y goles_visitante |
| Esd | matches/v2/list-by-date | usado siempre (colector_resultados.py:125; gateway_fuentes.py:126; gateway_cascada.py:110) | partidos_dia.hora_chile y kick_off_utc; Esd es UTC+7 (core/horario.py:14 y :35-43) |
| Resto de campos de la respuesta | matches/v2/list-by-date | no usado (no se conoce qué envía el proveedor; no hay respuesta real en el repo) | ninguno |

## Diferencias documentación ↔ código

La documentación no se pudo leer. Cada diferencia es un supuesto del código sin confirmar, salvo que se diga lo contrario.

- **Ruta y parámetros:** la URL con `Date=YYYYMMDD` aparece escrita dos veces (`services/gateway_fuentes.py:25` y `services/source_health.py:53`); el colector reutiliza la constante `gateway.LIVESCORE6_URL` (`colector_resultados.py:249`). Si cambia, fallan las dos a la vez sin mensaje específico.
- **Zona horaria de Esd:** el código dice UTC+7 (`core/horario.py:14`). La medición la hizo el proyecto el 2026-11-14 (`.claude/rules/instantes-en-utc-y-hora-de-chile.md`), no la documentación.
- **Coste de la sonda diaria:** `services/source_health.py:46-50` dice que la sonda mide «fuentes gratuitas o de cuota diaria», pero `source_health.py:53` incluye LiveScore6, y `core/conexiones.py:94` la describe como «cuota de tu plan en RapidAPI». El propio código gasta una petición diaria de una fuente que considera de pago por llamada. El consumo real no se midió.
- **La cascada no cuenta para el tope:** `_livescore6_stages` (`gateway_fuentes.py:113-130`) no llama a `_registrar_peticion`. Solo lo hacen el colector (`colector_resultados.py:368`) y el verificador (`verificacion.py:153`). Verificado por Grep el 2026-12-09.
- **Estados:** la hoja de origen suponía que `verificacion.py:122` recibe el texto del proveedor. En el código, el mapa recibe el estado ya normalizado por `core/estados.py:10` (`FT` se convierte en `finished`, que es la clave del mapa). El nombre que usa el proveedor sigue SIN VERIFICAR.
- **Cabecera de cuota:** `colector_resultados.py:254` lee `x-ratelimit-requests-remaining`. La sonda (`source_health.py:34`) lee esa u otra cabecera. Si el proveedor no la envía, el restante queda vacío y no hay aviso de cuota. SIN VERIFICAR.

## Sin verificar

- Que `matches/v2/list-by-date` exista como está escrito, cómo se llame el parámetro de fecha y en qué zona horaria lo interpreta el proveedor (URL: https://rapidapi.com/apidojo/api/livescore6).
- Planes, precios, cuota diaria o mensual y coste por llamada. El código lo supone («cobra cada llamada»).
- Forma de la respuesta. El código lee `Stages`, `Snm`, `Cnm`, `Events`, `Eid`, `Eps`, `T1`, `T2`, `Tr1`, `Tr2`, `Esd`, `Img`, `Logo`, `CompImg`, `badgeUrl` y `CompN`, pero ninguno está verificado contra documentación. Las pruebas que los usan son sintéticas (`backend/tests/test_gateway.py:158-166`, `backend/tests/test_colector_resultados.py:31-38`; citadas por la hoja de origen, no releídas).
- Lista de estados del proveedor (`Eps`): `core/estados.py:4` cita «NS», «FT», «HT», «Postp.», «23'», «45+2'»; la hoja de origen cita también AET, PEN, PST, CANC, ABD, SUSP, 1H y 2H. Todo SIN VERIFICAR.
- Zona horaria de `Esd`: medida por el proyecto, no por la documentación.
- Cabecera `x-ratelimit-requests-remaining`: no documentada.
- Base de las URL de logos (`lsm-static-prod.livescore.com`, supuesta en `gateway_fuentes.py:59-65`).
- Existencia de `matches/v2/list-live`, `get-info`, `get-statistics`, `get-lineups`, `get-incidents` y `leagues/v2/…`. Los nombres vienen del encargo.
- Términos de uso, licencia, redistribución y entrenamiento de modelos: no leídos.
- Respuesta real: no hay ninguna guardada en el repo, y no se hizo ninguna petición porque cada llamada cobra.
