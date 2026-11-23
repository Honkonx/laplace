# Hoja de datos del modelo Laplace

Documenta con qué se entrena y se mide el modelo propio (`backend/api/ml/laplace/`): de dónde vienen los datos, qué contienen, qué licencia declara cada fuente y qué no se sabe. Describe el sistema de hoy; los números de la composición se regeneran con el comando de abajo.

## Composición (medida; se regenera con el comando de abajo)
Comando: `python backend/scripts/generar_hoja_de_datos.py` (solo lee los archivos locales; no sale a internet).

| Capa | Fuente | Partidos | Ligas | Desde | Hasta | Con tiros | Con cuotas de cierre |
|---|---|---|---|---|---|---|---|
| histórico (`football-data/partidos.csv.gz`) | football-data.co.uk | 137440 | 34 | 2012-03-02 | 2026-10-06 | 49.5 % | 80.4 % |
| histórico (`football-data/partidos.csv.gz`) | api-football | 12077 | 15 | 2022-01-20 | 2025-05-31 | 0.0 % | 0.0 % |
| histórico (`football-data/partidos.csv.gz`) | openfootball | 4395 | 6 | 2012-01-24 | 2025-05-04 | 0.0 % | 0.0 % |
| histórico (`football-data/partidos.csv.gz`) | football-data.org | 509 | 2 | 2025-02-05 | 2026-09-18 | 0.0 % | 0.0 % |
| actual (`actual/resultados_actuales.csv.gz`) | football-data.co.uk (actual) | 5159 | 34 | 2026-01-22 | 2026-11-09 | 38.9 % | 38.9 % |
| actual (`actual/resultados_actuales.csv.gz`) | espn (actual) | 371 | 1 | 2026-03-21 | 2026-11-11 | 0.0 % | 0.0 % |
| propios en vivo (`vivo/resultados_vivos.csv.gz`) | laplace_vivo | 775 | 43 | 2026-09-09 | 2026-11-12 | 0.0 % | 0.0 % |

- Una fila es un partido terminado con su marcador. Campos: liga, país, temporada, fecha, equipos (con nombre canónico), goles, y cuando la fuente los trae: tiros, tiros a puerta, córners, tarjetas, árbitro, cuotas de apertura y de cierre de varias casas y cuotas de más/menos de 2,5 goles.
- El modelo entrena con el histórico y la capa «actual»; los resultados propios en vivo (`laplace_vivo`) alimentan el estado del modelo y su verificación, no el entrenamiento fijo.
- Cobertura por liga y avisos de calidad: `backend/data/datos/football-data/RESUMEN.md` (generado por `scripts/normalizar_football_data.py`).

## Fuentes y licencias que declaran
| Fuente | Qué aporta | Licencia o términos (según la última lectura) | Estado |
|---|---|---|---|
| football-data.co.uk | resultados, tiros, cuotas de 34 ligas | limita el uso a particulares y **no** a entrenar productos con bots o IA | Lo decide quien mantiene el proyecto; los datos no viajan al repo público |
| api-football | resultados de 15 ligas (2022 a 2025) | términos leídos en la copia archivada del 2026-02-01: uso para pronósticos propios dentro de la aplicación, sin redistribuir ni vender el dato crudo (`ANEXO_S`); la página en vivo no se pudo leer el 2026-11-18 (desafío de Cloudflare) | Uso local; sin publicar el dato |
| openfootball | resultados de 6 ligas hasta 2025 | CC0-1.0 verificada por la API de GitHub (`ANEXO_S`) | Libre |
| football-data.org | 509 partidos de 2 ligas | términos sin leer (403/404 en la última lectura) | **Sin veredicto** |
| ESPN (capa «actual») | resultados de una liga (Serie B) | puntos de acceso no oficiales; términos sin leer | **Sin veredicto** |
| `laplace_vivo` | resultados que el propio sistema recoge | derivados de las fuentes que consulta el colector; heredan sus términos | Interno |

## Sesgos y límites conocidos
- **Cobertura desigual:** las cuotas y los tiros existen sobre todo en las ligas de football-data.co.uk; en el resto el modelo trabaja sin ellos y lo dice.
- **Competiciones de más de un país con el mismo nombre** (Serie B de Brasil o de Italia) se separan por país; hubo errores de mezcla corregidos (ver `docs/backend/MODELO_LAPLACE.md`).
- **Tramo reservado:** los partidos desde 2025-07-01 no se usan para decidir; ver «Segundo corte de prueba reservado» en `MODELO_LAPLACE.md`.
- **Qué no es:** no incluye lesiones, alineaciones ni xG; no es una muestra aleatoria del fútbol mundial.

## Lo que no se verificó
- Los términos actuales de football-data.org y ESPN.
- Que los marcadores de las ligas fuera de las cinco grandes coincidan con una segunda fuente (la comparación con openfootball cubre solo las cinco grandes; `ANEXO_T`).
