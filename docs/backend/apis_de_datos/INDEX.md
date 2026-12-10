# Catálogo oficial de las APIs de datos

Qué ofrece cada proveedor (todos sus endpoints, parámetros, campos, límites y coste, con la URL oficial y la fecha de lectura de cada afirmación) y qué hace Laplace con cada pieza: **usado siempre**, **usado poco**, **guardado sin uso**, **descartado al guardar** o **no usado**, con su destino (variable, `tabla.columna` o caché con su TTL).

Lo escribió una lectura de la documentación pública el 2026-12-09, contrastada con el código de `backend/api`. **No se hizo ninguna petición a ninguna API.** Lo que una página no dejó leer (403, JavaScript, 404) figura como `SIN VERIFICAR` en la sección «Sin verificar» de cada catálogo; las respuestas reales las trae `backend/scripts/muestrear_apis.py`, que ejecuta quien tiene las claves.

| Fuente | Catálogo | Para qué la usa Laplace |
|---|---|---|
| api-football (v3) | [api-football.md](api-football.md) | ids de partido, H2H, goles por equipo, predicciones, resultados |
| football-data.org (v4) | [football-data-org.md](football-data-org.md) | tablas de posiciones |
| football-data.co.uk | [football-data-co-uk.md](football-data-co-uk.md) | histórico del modelo (CSV); licencia pendiente de decisión |
| LiveScore6 (RapidAPI) | [livescore6.md](livescore6.md) | calendario del día y resultados; cobra por petición |
| BSD | [bsd.md](bsd.md) | xG, predicción externa, calendario alterno |
| The Odds API (v4) | [the-odds-api.md](the-odds-api.md) | cuotas 1X2 (peso 0,70 del consenso) |
| OddsPapi | [oddspapi.md](oddspapi.md) | sin llamador en producción |

- [OPORTUNIDADES.md](OPORTUNIDADES.md): por fuente, cada dato que la API da y hoy no se usa, con uso posible, cuota, riesgo, esfuerzo y estado; incluye cómo organizar mejor los datos y gastar menos peticiones.
- Marcas de lectura: `[C]` leído en la fuente oficial o verificado en el código; `[C~]` leído, pero el texto lo entregó un extractor (resumen); `[S]` de un buscador o de una copia de tercero; `[?]` no comprobado.
- Validación: `python backend/scripts/validar_catalogo_apis.py` comprueba la estructura (no que lo escrito sea cierto).
- Hojas de hechos de la lectura (con las citas completas): `.qa/hechos/doc_*.md` (carpeta de trabajo, no versionada).
- Fotos con fecha que dieron origen: `un documento archivado del autor (no publicado)`.
- [USO_POR_MODULO.md](USO_POR_MODULO.md): quién pide, guarda y muestra cada dato (servicios, rutas, trabajos, bots, agente, web), qué se corrigió y qué queda abierto (`DA-17`).
- [USO_DE_LA_IA.md](USO_DE_LA_IA.md): qué recibe, devuelve y guarda cada proveedor de IA, y los riesgos abiertos (`DA-18`).
