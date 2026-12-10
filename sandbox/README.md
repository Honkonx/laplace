# Sandbox de Laplace

Entorno simulado para repetir el pasado y entrenar el modelo con datos propios o inventados, sin tocar la base de datos, el modelo vigente ni nada del sistema. Complementa al bot (la lógica del backend), al modelo y a su entrenamiento.

Qué permite:

- **Repetir el pasado a ciegas:** el modelo recibe partidos sin marcador, pronostica, y el marcador oculto se entrega después para medir qué tan bien lo hizo. Se compara contra la tasa base de la liga y, si hay cuotas, contra el mercado sin margen.
- **Inventar ligas con verdad conocida:** al conocer la probabilidad real de cada partido (el oráculo), se mide cuánto se aleja el modelo de la verdad.
- **Entrenar con datos propios** hasta una fecha de corte y evaluar el modelo en lo que viene después.

Todo son estimaciones sobre partidos pasados o inventados: no son certezas ni consejos de apuesta.

## Primer experimento en cinco minutos

Con el entorno de Python de la instalación (el mismo que usa el backend), desde la raíz del proyecto:

```
python sandbox/laplace_sandbox.py inventar --semilla 3 --escenario balanceada --equipos 10 --temporadas 3
python sandbox/laplace_sandbox.py ventana sandbox/salidas/datos/balanceada_s3.csv --desde 2022-08-01 --hasta 2022-11-30
python sandbox/laplace_sandbox.py entrenar sandbox/salidas/datos/balanceada_s3.csv --corte 2022-08-01
```

Cada comando imprime un resumen y escribe un `.json` y un `.md` en `sandbox/salidas/informes/`. Para comparar dos corridas (por ejemplo, dos máquinas o dos semillas):

```
python sandbox/laplace_sandbox.py comparar sandbox/salidas/informes/ventana_A.json sandbox/salidas/informes/ventana_B.json
```

## Comandos

| Comando | Qué hace |
|---|---|
| `inventar` | Genera una liga con verdad conocida. Escenarios: `balanceada`, `dominante`, `empates`, `mucho_ruido`, `cambio_de_forma` (la fuerza de cada equipo cambia entre temporadas) y `ascendido` (un equipo débil aparece solo en la última temporada). La misma semilla da siempre los mismos partidos. |
| `importar` | Valida y convierte datos propios (CSV o JSON) a un archivo del sandbox. La procedencia (`real` o `sintetico`) es obligatoria. |
| `ventana` | Repite un rango de fechas: entrena solo con lo anterior, pronostica, y verifica con el marcador oculto. |
| `temporada` | Igual, sobre los últimos `--dias` días de los datos (la temporada ciega). |
| `entrenar` | Entrena con lo anterior a `--corte`, guarda el modelo en `sandbox/salidas/modelos/` y lo evalúa después del corte. Nunca promueve ni toca el modelo vigente. |
| `informe` | Vuelve a escribir el `.md` de un resultado. |
| `comparar` | Diferencias entre dos resultados. |

`python sandbox/laplace_sandbox.py --help` y `<comando> --help` listan las opciones.

## Formato de los datos

Una fila por partido jugado, con estas columnas (el orden no importa):

| Columna | Contenido |
|---|---|
| `fecha` | `AAAA-MM-DD` |
| `liga` | código o nombre de la liga |
| `local`, `visitante` | nombres de los equipos (deben ser distintos) |
| `gl`, `gv` | goles del local y del visitante: enteros entre 0 y 30 |
| `cuota_local`, `cuota_empate`, `cuota_visitante` | opcionales, las tres juntas, mayores que 1 |

`importar` también entiende, además del formato canónico:

- **CSV de football-data.co.uk** (`Div`, `Date`, `HomeTeam`, `AwayTeam`, `FTHG`, `FTAG` y cuotas `B365`, `PS`, `Avg`), con separador `,`, `;` o tabulación, con o sin BOM y fechas de dos o cuatro cifras.
- **JSON de openfootball** (`{"name": ..., "matches": [{"date", "team1", "team2", "score": {"ft": [g1, g2]}}]}`); los partidos sin marcador final se omiten.

Se rechaza el archivo entero ante una fila inválida (fecha imposible, goles negativos o no enteros, partido duplicado, un equipo contra sí mismo, cuota menor o igual a 1), ante rutas con `..` y ante archivos de más de 50 MB. Nada se descarga: el comando no abre conexiones a otras máquinas.

En `plantillas/` hay un ejemplo de cada formato, con equipos inventados.

## De dónde sacar datos propios

El sandbox no trae ni descarga datos reales. Quien quiera usarlos los obtiene por su cuenta y revisa la licencia de cada fuente:

| Fuente | Licencia y uso |
|---|---|
| openfootball (repositorios públicos de fixtures y resultados) | CC0-1.0 (dominio público): se puede usar libremente. |
| football-data.co.uk | Sus términos limitan el uso a particulares y no permiten entrenar productos con bots o sistemas de IA. Si se usa, es para experimentos personales; el resultado no se redistribuye ni se publica. |

Una fuente que no figura aquí requiere leer su licencia antes de usarla.

## Qué garantiza

- **Aislamiento:** cada comando trabaja sobre una base temporal con las migraciones reales y escribe solo en `sandbox/salidas/`. No toca la base de datos real, el archivo de configuración, los artefactos ni el modelo vigente.
- **Sin red:** mientras corre, conectarse a otra máquina falla.
- **Sin fugas del futuro:** el modelo solo ve partidos anteriores al día que pronostica; cada informe audita que no hubo fugas.
- **Reproducible:** el informe rotula la procedencia de los datos, la ventana, la versión y la huella de los datos; dos corridas con los mismos datos dan las mismas cifras.

## Cómo leer un informe

- **Acierto 1X2** frente a «siempre el resultado más común» de la liga.
- **Log loss, RPS y Brier** del modelo frente a la tasa base: un valor menor es mejor, y el intervalo de confianza dice si la diferencia se distingue del azar.
- **Mercado:** cuánto más pierde (o gana) el modelo que las cuotas sin margen en los mismos partidos. Un valor positivo significa que el mercado fue mejor.
- **Oráculo** (solo con datos inventados): cuánto le falta al modelo para igualar a la verdad conocida.

Con pocos partidos los intervalos son anchos: una diferencia pequeña con un intervalo que cruza el cero no se puede distinguir del azar.

## Banco de pruebas de la IA (`ia`)

Mide cómo se comporta la IA del análisis cuando **no conoce el resultado**: a cada IA se le entrega solo el prompt de producción, armado con lo que se sabía antes del partido, y el marcador se compara después. Sirve para ver **qué entra, qué sale, cómo razona** y qué pasa con pocos o muchos datos.

```
python sandbox/laplace_sandbox.py ia --casos 20 --repeticiones 2                                   # proveedor simulado: valida el arnés, sin IA ni red
python sandbox/laplace_sandbox.py ia --fuente historica --liga E0 --desde 2024-01-01 --casos 30    # partidos reales con el resultado oculto
python sandbox/laplace_sandbox.py ia --proveedor real --acepto-gastar-cuota --tope-llamadas 40      # IA real: GASTA CUOTA y envía los prompts a los proveedores
```

Niveles de datos (el mismo partido en todos): `ninguno` (solo nombres), `pocos` (forma y goles), `medio` (+ tabla y H2H), `sin_referencia` (+ cuotas, sin la referencia del consenso), `mucho` (todo lo de producción) y `contrario` (cuotas invertidas: datos engañosos). Formatos: `texto` y `json`.

El informe (`sandbox/salidas/ia/*.md`) trae, por nivel y formato: respuestas interpretables, acierto con intervalo frente a «siempre local», al favorito por cuotas y al techo del oráculo, acuerdo con el consenso, cifras inventadas, consistencia entre repeticiones, latencia y tokens; además cuánto cambia el pick al dar más datos y **transcripciones** del prompt y de la respuesta. Los resultados del proveedor `simulado` miden el arnés y nunca a una IA. No se usan las tasas base históricas (traerían el futuro).
