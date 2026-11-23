# Modelo Laplace — el modelo estadístico propio

El modelo **pronostica**: 1X2, goles esperados, marcadores probables, ambos marcan, más/menos y una confianza. **No decide si algo se publica**: esa política es del agente.
Bot (la lógica del backend), agente y modelo son tres piezas independientes que se conectan por contrato; si el modelo cae, las otras dos siguen con el consenso del bot y lo dicen.
Funciona sin IA: todo es Python y matemáticas (Elo, tasas de gol, regresión logística, matriz de Poisson con Dixon-Coles). Ninguna llamada a un LLM entra al cálculo; las IAs solo **consumen** su resultado.

## Piezas (código en `backend/api/ml/laplace/`)

| Módulo | Qué hace |
|---|---|
| `pronostico.py` | De (λ local, λ visitante) a toda la salida: matriz de goles Dixon-Coles, 1X2, ambos marcan, más/menos 1,5/2,5/3,5, cinco marcadores, confianza (1 − entropía normalizada: dispersión, no acierto garantizado). |
| `simulacion.py` | Mundos con verdad conocida (`simular`), producto de semillas × rejilla (`simular_masivo`), exportar e **importar** CSV/JSON con procedencia (`real`/`sintetico`); rechaza el archivo entero si una fila es inválida. |
| `entrenamiento.py` | Elo + tasas de gol con memoria exponencial → regresión logística multinomial propia (sin numpy). Características solo con lo anterior a cada partido. `evaluar_comparando`: walk-forward contra tasa base, Dixon-Coles semanal, mercado y oráculo. |
| `goles.py` | Mercados de goles **calibrados y validados**: encoge las λ hacia la media de la liga, calibra ambos marcan y más de 1,5/2,5/3,5 con una logística y los valida con el último 15 % de cada liga. Solo los que ganan a la tasa base quedan en `validados`. |
| `apilado.py` | 1X2 propio + cuotas sin margen (regresión logística). Se ofrece aparte como `p1x2_con_mercado`, solo si le ganó al mercado solo en la evaluación; nunca reemplaza al `p1x2` propio. |
| `ml/comparacion.py` | **Significancia**: diferencia pareada de pérdida entre dos pronósticos sobre los mismos partidos, con error estándar, z, Diebold-Mariano-HLN e IC95 por bootstrap en bloques de semanas. Puerta de calidad: z ≥ 3 y ≥ 0,001. |
| `registro.py` | Persistencia en las tablas `ml_*`. Pesos como JSON en `ml/artefactos/laplace/` con SHA-256 (no se publican). `promover`: sombra → activo solo con evidencia y con nombre de quien aprueba. |
| `servicio.py` | `pronosticar_partido`: modelo activo → si no, respaldo Dixon-Coles con `degradado: true` → si no, `ok: false` con motivo. El modelo en sombra corre en paralelo y se registra, pero no responde. Un artefacto cuya huella no coincide no se sirve. |
| `liga.py` | Simulación de temporadas (Monte Carlo) con semilla, desempates y cupos; escenarios y caminos exactos (≤ 8 partidos). El bucle corre en Rust o Go si están compilados (`MOTORES_NATIVOS.md`) y en Python si no. |
| `explicacion.py`, `incertidumbre.py` | El «por qué» (contribución de cada variable al logit, exacta y descriptiva) y un intervalo al 80 % por probabilidad que describe la incertidumbre de los pesos, no el azar del resultado. |

## Datos y modelo jerárquico
Un solo modelo se entrena con **todas las ligas** y lleva el estado **por liga** (Elo, tasas de gol y media de goles de cada una en `ligas[COD].estado`); los pesos de la regresión son universales. Así un equipo se pronostica con el conocimiento de su liga sin reaprender el fútbol en cada una. Especializar los pesos por liga se probó y no mejora (queda apagado, `especializar=False`).
Cada artefacto trae su linaje (semilla, huella de los datos, versión de variables, huella del código): dos entrenamientos con los mismos datos dan el mismo artefacto byte a byte. `tarjeta.py` genera la ficha del modelo y `GET /api/v1/ml/modelo` la expone sin rutas ni secretos.
Los datos y los modelos entrenados no viajan al repositorio público: salen de fuentes con licencia propia (`HOJA_DE_DATOS_MODELO.md`). Sin ellos el producto funciona con cuotas y lo dice.

## Contrato HTTP (versión `ml-1`, `routers/ml_modelo.py`)
- `POST /api/v1/ml/predict` `{local, visitante, liga?, partido_id?}` → pronóstico (120/min por IP; cálculo local, sin costo externo, no deja rastro).
- `GET /api/v1/ml/health` → si hay modelo activo. `GET /api/v1/ml/models` → modelos y métricas (administrador). `GET /api/v1/ml/tools` → la herramienta en formato Anthropic y OpenAI.
- `POST /api/v1/ml/predict/interno`: igual, pero exige `x-laplace-ml-key` (`ML_API_KEY` del `.env`; vacía = el endpoint no existe), acepta `partido_id` y deja rastro. La respuesta nunca incluye la clave ni rutas locales. `python backend/scripts/modelo_laplace.py generar-clave` crea la clave sin mostrarla.
- Herramienta del agente `modelo.pronosticar` (solo lectura): llama a ese endpoint y, si no responde, devuelve `degradado`.

## Contrato `ml-2` (`routers/ml_capacidades.py`, prefijo `/api/v2/ml`)
Todas las rutas exigen `x-laplace-ml-key` (sin clave configurada no existen: 404; clave mala: 401). Solo lectura y sin estado; esquema cerrado, cuerpo ≤ 1 MB; el error siempre es `{"ok": false, "error": entrada_invalida|limite_excedido|datos_insuficientes|no_validado|modelo_no_disponible, "campo", "maximo", "corregible"}` con HTTP 422. Toda salida lleva `contrato`, `capacidad`, `version_modelo`, `semilla`, `huella_entrada`, `huella_salida` y `validado`.

| Ruta | Qué hace |
|---|---|
| `GET /capacidades`, `GET /tools` | Qué hay y las herramientas (`laplace_pronosticar`, `laplace_simular_temporada`, `laplace_verificar_afirmacion`) |
| `POST /sim/temporada` | Monte Carlo del resto de la temporada (≤ 20.000 simulaciones, ≤ 24 equipos, ≤ 500 pendientes): probabilidad de cada posición, puntos y cupos; reproducible con la semilla |
| `POST /sim/escenario` | «¿Y si…?»: resultados forzados o condicionados con aleatorios comunes y diferencia contra la base |
| `POST /sim/caminos` | Enumeración exacta de los 3^k resultados 1X2 de ≤ 8 partidos con su probabilidad |
| `POST /eval/comparar` | Dos listas de pronósticos sobre los mismos partidos: diferencia de log loss, z, Diebold-Mariano-HLN, IC95 y si cumple la puerta |
| `POST /verificar` | Recalcula la cifra que afirmó una IA (solo campos validados) y responde `coincide`/`difiere`; **no corrige** la cifra |

## Uso
```
python backend/scripts/modelo_laplace.py simular --semilla 7 --equipos 16 --temporadas 4 --csv salida.csv
python backend/scripts/modelo_laplace.py entrenar --importar partidos.csv --procedencia real --nombre laplace-real --guardar
python backend/scripts/modelo_laplace.py promover --modelo 3 --aprobado-por <nombre>
python backend/scripts/modelo_laplace.py estado                        # modelos, evaluaciones y cuánta evidencia en vivo falta
python backend/scripts/evaluar_modelo_laplace.py --max-ligas 6         # evaluación real, solo lectura
```
Sin `--guardar` no se escribe en la base. Para experimentar con datos propios o inventados sin tocar nada del sistema existe el sandbox (`sandbox/README.md`).

## Reglas que no se rompen
- Una simulación nunca se confunde con un partido real: toda muestra lleva procedencia; la evaluación final es con partidos reales no vistos.
- Ningún modelo pasa de sombra a activo sin evidencia y un aprobador. Un modelo nuevo se mide siempre contra la tasa base y contra el mercado sin margen sobre los **mismos** partidos.
- Tres tramos de fechas (`CORTE_RESERVADO` en `ml/datos.py`): **desarrollo** (antes de 2023-07-01, elige hiperparámetros), **prueba** (2023-07-01 a 2025-07-01, decide si algo gana) y **reservado** (desde 2025-07-01, solo se reporta aparte y no decide nada). Una prueba falla si el afinado vuelve a mirar el reservado. Límite honesto: los experimentos anteriores al corte ya miraron todo lo posterior a 2023-07; el tramo reservado está protegido desde que se definió, no es un conjunto virgen.

## Medición de referencia (10 de noviembre de 2026; 6 ligas, 10.058 partidos de prueba desde 2023-07-01; entrenado antes)
| | log loss | RPS |
|---|---|---|
| Tasa base | 1,0729 | 0,2260 |
| Dixon-Coles semanal | 1,0510 | 0,2181 |
| **Modelo propio** | **1,0512** | **0,2184** |
| Mercado (solo 5.255 con cuotas) | 1,0327 | 0,2148 |

Lectura: el modelo propio mejora claramente a la tasa base y **empata** con Dixon-Coles; **no** supera al mercado. Su valor es la independencia, la calibración (ECE 0,028) y la salida completa (goles, marcadores, totales), no una ventaja de acierto. Reproducible con `evaluar_modelo_laplace.py`.
Con el modelo jerárquico sobre 49 ligas (44.289 partidos de prueba desde 2023-07-01): log loss 1,0214 y RPS 0,2101 frente a 1,0712 y 0,2272 de la tasa base; el mercado, sobre otro subconjunto (20.960 partidos con cuotas), 0,9957 y 0,2018.
Repetir el pasado a ciegas con reloj simulado (`backend/scripts/maquina_del_tiempo.py`, o `sandbox/laplace_sandbox.py` con datos propios) da la misma conclusión: mejor que la tasa base, por detrás del mercado.

## Mercados de goles y variantes
- **Mercados de goles calibrados.** Las λ crudas daban mercados peores que la tasa base fuera de muestra por ser demasiado extremas; `goles.py` las encoge y calibra. Medido en 43.602 partidos de prueba (log loss; menos es mejor): ambos marcan 0,6864 (tasa base 0,6899), más de 1,5 0,5573 (0,5616), más de 2,5 0,6814 (0,6875), más de 3,5 0,5879 (0,5944). Las mejoras son pequeñas pero reales y la calibración es pareja.
  Lo que se muestra lo decide la validación, no el código: el artefacto trae `goles.util` por mercado y la salida trae `validados`; `servicio.publico` y `resumen_para_consumidores` quitan lo no validado.
- **Apilado con cuotas** (entrada opcional `cuotas: [local, empate, visitante]`): en 20.960 partidos con cuotas, modelo 1,0131, mercado 0,9957, apilado 0,9946. Mejora real pero de ≈ 0,001: por eso es una lectura aparte (`p1x2_con_mercado`).
- **Tiros y tiros a puerta** (variante `v1.1`, en sombra): cuatro variables extra con un enrutador por liga (las que traen tiros usan pesos propios). Mejora medida de 0,0027 de log loss (z = 8,6) frente a la versión sin tiros. Depende de la licencia de los datos de tiros y de capturar tiros en vivo, así que no se promueve sola.
- **Medido y descartado:** especializar los pesos por liga (43.602 partidos de prueba: 1,02202 contra 1,02197 del universal).

## Operación
- Entrenar y guardar: `modelo_laplace.py entrenar-real --guardar` (queda en sombra). Promover exige 200 casos en sombra **o** una evaluación histórica real de ≥ 2.000 partidos con ≥ 0,02 de ventaja de log loss sobre la tasa base, y escribe el puntero `ml/artefactos/laplace/vigente.json`.
- **Reentreno semanal** (`modelo_laplace_reentreno`, domingo 04:30 hora de Chile): reentrena por subproceso con el histórico y la capa en vivo, mide con el corte fijo 2023-07-01 y registra el modelo nuevo en sombra; lo **promueve solo si pasa todas las guardas**: ventaja ≥ 0,02 sobre la tasa base, no peor que el activo por más de 0,002, ≥ 40 ligas y ≥ 90 % de las filas del activo. Si falla alguna, el activo se conserva y el motivo queda en el registro del trabajo. `LAPLACE_REENTRENO_AUTOMATICO=0` lo apaga.
- **Evidencia en vivo** (`modelo_laplace_sombra`, 07:45 y 16:45 hora de Chile): registra el pronóstico del modelo y el de Dixon-Coles para los partidos próximos que el bot ya conoce (sin gastar cuota de ninguna API), evalúa contra los resultados verificados y emite una alerta una sola vez al cruzar 50 (exploratoria) y 200 (promoción) partidos con resultado. `comparar_en_vivo` compara `laplace_modelo` contra cada otra variante sobre los mismos partidos.

## Integración
- **Modelo → bot:** `motor.analizar_partido` agrega `modelo_laplace` (resumen compacto) **fuera del consenso**: el pick del bot no cambia. Lo lee por el puntero `vigente.json` con verificación de huella; si falla o no cubre el partido, el campo es `null` y todo sigue igual.
- **Modelo → agente:** `sports.predict` añade `resumen.modelo_laplace`; el agente decide qué hacer con eso. La redacción con IA puede citar las cifras del modelo y se rechaza si inventa una.
- **Modelo → IA por API:** `GET /api/v1/ml/tools` entrega la herramienta; cualquier IA con llamadas a herramientas llama a `POST /api/v1/ml/predict`. **No** se inyecta en el prompt del análisis con IA a propósito: ese prompt contrasta contra el modelo estadístico y debe seguir siendo independiente.
- **Dónde se ve:** una línea en el mensaje de Telegram del bot, un párrafo «Modelo Laplace (lectura aparte, no cambia el pick)» en la web y la PWA, y el texto del agente. Con «Sin pronóstico» la lectura del modelo no se muestra para no contradecir su propia razón.
- **¿Da lo mismo que el bot?** Sobre 20.960 partidos de prueba con cuotas de apertura: sin cuotas el bot es casi el modelo (mismo pick 96,6 %, correlación 0,991); con cuotas el bot es casi el mercado (96,8 %) y el modelo difiere ≈ 4 puntos porque no ve las cuotas. Log loss: modelo 1,0131, bot sin cuotas 1,0118, bot con cuotas 0,9982, mercado 0,9957. El consenso con cuotas es una aproximación.

## Simulador de temporadas
`backend/scripts/backtest_temporadas.py` congela el modelo al 60 % de cada temporada de 10 ligas europeas (57 temporadas), simula el resto y compara con la tabla final real. Sin incertidumbre de fuerza el intervalo p05–p95 cubría 83,9 % de los equipos; con `sigma_fuerza` = 0,12 cubre 90,1 %. El error de los puntos finales esperados (4,43) supera a extrapolar los puntos actuales (4,76) y el Brier del campeón (0,222) a repartir por puntos actuales (0,609). El simulador solo se declara `validado` si existe ese backtest en la máquina y se hizo con el mismo sigma.
El núcleo en Go ejecuta el bucle ×19,7 con 10.000 temporadas; Rust, cuando está compilado, es el primero de la cadena (`MOTORES_NATIVOS.md`). La salida declara el `motor` que corrió.
