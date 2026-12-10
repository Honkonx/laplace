# La IA como fuente y destino de datos

**Fecha:** 2026-12-09.

Qué recibe y qué devuelve cada proveedor de IA, quién la llama, qué se guarda y qué se descarta. Lectura del código hecha por un ayudante y comprobada en lo estructural
(las citas apuntan a archivos y líneas que existen) y en tres afirmaciones clave, releídas a mano. Nada se llamó a la red. Regla: la IA explica y contrasta; las probabilidades salen de modelos medidos.

## Corregido en esta ronda a partir de esta lectura
| Hallazgo | Corrección | Prueba |
|---|---|---|
| El prompt de análisis inventaba «2/5 victorias» cuando faltaba la forma y dejaba `Goles/partido:` en blanco | «sin dato» explícito y una línea `CALIDAD DE LOS DATOS` (versión `analisis.v3-*`) | `test_el_prompt_no_inventa_la_forma_ni_los_goles_cuando_faltan` |
| La cascada usaba un orden fijo aunque Gemini rendía 59 % y Groq 93 % | `orden_efectivo`: orden por la tasa de éxito de 7 días (≥ 10 intentos); un orden fijado con `AI_ROUTING_<ROL>` no se toca | `test_ai_cascada_medida.py` |
| Un 429 gastaba un intento en cada mensaje | el proveedor se aparta lo que pide `Retry-After` (5 min por defecto, tope 15) | `test_un_429_aparta_al_proveedor_y_la_cascada_sigue` |
| La ruta con herramientas no respetaba el enfriamiento y contaba éxito con texto vacío | `apartar_proveedor` y `esta_apartado` compartidos; vacío cuenta como fallo | `test_la_ruta_con_herramientas_tambien_respeta_el_enfriamiento` |
| El mismo usuario pagaba la IA otra vez con los mismos datos | caché de 6 h por usuario, partido y contenido del prompt; una salida inválida no se guarda | `test_mi3_el_mismo_usuario_…` |
| La razón de la IA del canal se publicaba sin depurar cifras | `_depurar_razones` quita la razón con cifras que no están en el prompt | `test_la_razon_de_la_ia_del_canal_no_publica_cifras_sin_respaldo` |

## Decisiones y riesgos que siguen abiertos
- `ia_simple_laboratorio.py` pide al modelo de lenguaje `prob_local`, `prob_empate` y `prob_visitante` y se guardan en el laboratorio. Es una prueba en sombra, pero contradice «la IA no produce probabilidades»: decide el autor si se mantiene como experimento medido o se retira.
- `consenso_ia.py`: si el estadístico queda indeterminado, el pick final lo elige la IA (en el análisis 1 a 1); en el canal no se comprobó la salvaguarda de «Sin pronóstico».
- `metricas_ia_proveedor` se escribe en cada intento con sesión propia y no se purga.
- El banco de pruebas (`sandbox/banco_ia.py`) usa temperatura 0,2 y 800 tokens; producción usa 0,4 y 1024: lo que mide no es la configuración real.
- Doble llamada posible en el agente (`agent_ia_herramientas` devuelve `None` tras una llamada y `agent_runtime` llama otra vez): frecuencia sin medir.
- La clave de Gemini viaja en la URL; los errores registrados la ocultan, pero no se comprobó el registro de `httpx` en nivel `INFO`.
- Los cupos de `ia_simple` se cuentan por día UTC en un lugar y por fecha de Chile en otro.

Fecha de la lectura: 2026-12-09. Método: lectura directa del código. No se usó `docs/`, no se leyó `.env`, no se llamó a ninguna IA ni a red y no se tocó la base. Todas las referencias son `archivo:línea` comprobadas en el archivo real. Lo que no se comprobó figura como `SIN VERIFICAR`.

Regla del proyecto aplicada: la IA explica y contrasta, no produce probabilidades. Los puntos que la contradicen están en «Huecos y riesgos».

Rutas base: `backend/api/services/` abreviado como `services/`; `backend/api/` como `api/`.

---

## 1. Proveedores y cascada

### 1.1 Proveedores (`services/ai_client.py`)

| Proveedor | Modelo (default) | Límite conocido | Timeout | Clave / URL |
|---|---|---|---|---|
| `gemini` | `GEMINI_MODEL` = `gemini-flash-lite-latest` (`api/core/config.py:72`) | SIN VERIFICAR (cuota de Google no está en el código) | 20 s (default `_Proveedor.timeout`, `ai_client.py:87`) | `GOOGLE_API_KEY`; la clave va en el **query string** `params={"key": ...}` (`ai_client.py:114`); URL `ai_client.py:50` |
| `groq` | `GROQ_MODEL` = `openai/gpt-oss-120b` (`config.py:70`) | SIN VERIFICAR; el comentario dice «sin rate limit visible» (`ai_client.py:18`) | 20 s | `GROQ_API_KEY`; URL `ai_client.py:49`; formato OpenAI (`ai_client.py:94-109`) |
| `openrouter` | `OPENROUTER_MODEL` = `baidu/ernie-5.5-flash-preview:free` (`config.py:75`) | Modelo `:free`; el comentario de `config.py:75` dice que el pool compartido da 429 con otros modelos | 20 s | `OPENROUTER_API_KEY`; URL `ai_client.py:51`; formato OpenAI |
| `ollama_cloud` | `OLLAMA_CLOUD_MODEL` = `gpt-oss:120b` (`config.py:83`) | Plan free; el comentario de `ai_client.py:197` y `:238` indica un 402 real (sin créditos) | 30 s (`ai_client.py:197`) | `OLLAMA_API_KEY` (solo participa si hay clave, `ai_client.py:195`); URL `ai_client.py:53`; respuesta en `message.content`, el razonamiento en `message.thinking` se ignora (`ai_client.py:172-174`) |
| `claude` | `CLAUDE_MODEL` = `claude-sonnet-4-6` (`config.py:64`) | Comentario: «sin créditos hoy» (`config.py:63`) | 30 s (`ai_client.py:201`) | `ANTHROPIC_API_KEY`; URL `ai_client.py:52`; header `anthropic-version` (`ai_client.py:141`) |

Variables de entorno de otro proveedor sin uso aparente: `OLLAMA_LOCAL_URL` y `OLLAMA_LOCAL_MODEL` (`config.py:84-85`). En `_PROVEEDORES` (`ai_client.py:177-204`) no hay ningún proveedor local. `services/ai_metrics.py:4` menciona «Ollama cloud/local», pero no hay código local. Uso de esas variables: SIN VERIFICAR fuera de config.

### 1.2 Orden de la cascada por rol

| Rol | Orden default | Dónde se define | Override |
|---|---|---|---|
| `bot` | gemini → groq → ollama_cloud → openrouter → claude | `ai_client.py:64` (`_ORDEN_GENERAL`), `:66` | `AI_ROUTING_BOT` (`config.py:92`) |
| `canal` | igual que `bot` | `ai_client.py:67` | `AI_ROUTING_CANAL` (`config.py:93`) |
| `laboratorio` | igual que `bot` | `ai_client.py:68` | `AI_ROUTING_LABORATORIO` (`config.py:95`) |
| `agente` | ollama_cloud → groq → gemini → openrouter → claude | `ai_client.py:69` | `AI_ROUTING_AGENTE` (`config.py:94`) |

- Resolución: `orden_proveedores` (`ai_client.py:207-225`). Un rol desconocido cae a `bot` (`:212-214`). Un nombre desconocido se ignora con warning (`:221-222`). Si la lista queda vacía, se usa el default (`:225`).
- Un proveedor sin clave se salta (`ai_client.py:270`). Un proveedor en enfriamiento se salta (`:270`).
- Cascada: `generar_texto_ia_con_meta` (`ai_client.py:310-327`). Lanza `AnalisisIAError` solo si todos fallan (`:327`).
- Presupuesto total de la cascada: 45 s (`ai_client.py:231`), reintento único (`:232`), backoff 0,6 s (`:233`). Cada intento toma `min(timeout, límite restante)` y se omite si queda menos de 1 s (`:276-280`).
- Herramientas nativas (`ai_herramientas.py`): solo `gemini`, `groq`, `openrouter` (`ai_herramientas.py:21`, `:169-170`). En el rol `agente` el orden efectivo queda groq → gemini → openrouter.

### 1.3 Errores y manejo (en `ai_client._intentar`, `ai_client.py:262-307`)

| Caso | Comportamiento | Referencia |
|---|---|---|
| 429 o 5xx | Un reintento tras 0,6 s; si vuelve a fallar, se pasa al siguiente proveedor. No se enfría. | `ai_client.py:256-259`, `:274`, `:294-296` |
| 401, 402, 403, 404 | Sin reintento. Enfriamiento de 6 h (`SEGUNDOS_FUERA_POR_CONFIGURACION`). Se registra en `_FUERA_HASTA`. | `ai_client.py:237-239`, `:252-253`, `:301-303` |
| Timeout, error de red, otra excepción | Sin reintento; siguiente proveedor. | `ai_client.py:304-305` |
| Respuesta sin texto (vacía) | Cuenta como fallo con error «respuesta sin texto»; siguiente proveedor. | `ai_client.py:288-292`, `:292` |
| Gemini sin candidato de texto | `ValueError` → fallo, siguiente proveedor. | `ai_client.py:126-136` |
| Todos fallan | `AnalisisIAError`. Cada llamador decide: degradar a solo estadístico, o responder con reglas. | `ai_client.py:327`; ver §2 |
| Cancelación de la tarea | `asyncio.CancelledError` no se captura (es `BaseException`). | `ai_client.py:293` |

Un enfriamiento de 6 h vive solo en memoria de proceso (`ai_client.py:239`) y se borra al reiniciar (`:242-243`, `api/routers/ops.py:128`).

---

## 2. Llamadores

Tamaños de prompt: SIN VERIFICAR. Lo único que cuantifica el código es `tokens_entrada = len(prompt)//4` en el banco (`sandbox/banco_ia.py:293`).

| Llamador (archivo:línea) | Rol | Entrada | Salida esperada | Se guarda | Se descarta | Errores |
|---|---|---|---|---|---|---|
| `services/analisis_completo.py:146` (`generar_texto_ia(prompt)`, dentro de `_combinar_con_ia`, `:133`) | `bot` (default `ai_client.py:330`) | `construir_prompt_analisis(d, estructurado=settings.AI_ANALISIS_JSON)` (`analisis_completo.py:145`; `AI_ANALISIS_JSON=True` por default, `config.py:137`). Campos: partido, liga, tabla (`standings_info`, máx. 600), H2H (máx. 600), odds (máx. 300), `resumen_estadistico` (máx. 1500), forma y goles, y tasas base históricas (`ai_prompts.py:48-61`). Un dato faltante usa un texto por defecto («Datos de tabla no disponibles…», `ai_prompts.py:77`) y la regla 10 pide «Sin datos» (`ai_prompts.py:124`). | JSON `analisis.v1` (`ai_prompts.py:196`; esquema en `ai_salida.py:21-28`). Si no es JSON se acepta como texto (`ai_salida.py:97-98`). | Texto final en `analisis_individuales` vía `analisis_repo.guardar_analisis_individual` (`analisis_completo_persistencia.py:34-37`). Texto IA y usuario validador en `consenso_ia_validacion.texto_ia` (`api/models/predicciones.py:193`; escritura en `consenso_ia_repo.py:62-155`, llamada en `analisis_completo.py:161-164`), TTL 12 h (`consenso_ia_repo.py:36`, `:91`). | Líneas con cifras que no están en el prompt (`consenso_ia.py:143-164`, llamado en `analisis_completo.py:152`). Un `pick` que no se reconoce como local, visitante o Empate (`ai_salida.py:49-55`). | `ai_salida.SalidaInvalida` se convierte en `AnalisisIAError` (`analisis_completo.py:149-151`). `AnalisisIAError` degrada a solo estadístico (`analisis_completo.py:165-166`). |
| `services/analisis_completo.py:139-141` (lectura, no llamada) | `bot` | `consenso_ia_repo.leer_validado` por `match_id`. | Texto ya validado por otro usuario. | No escribe. Sin llamada al proveedor. Devuelve `ia_llamada_real=False` (`analisis_completo.py:141`, `:133-136`). | Entrada expirada (`consenso_ia_repo.py:51`). | Ninguno. |
| `services/ai_critico.py:70` (`generar_texto_ia`, dentro de `criticar`) | `bot` (default) | `prompt_critico` (`ai_critico.py:22-33`): resumen del consenso y texto de la IA, con delimitadores. | JSON cerrado: coherencia 0-1 y hasta 3 textos por lista (`ai_critico.py:36-62`). | `combinado["critico"]` (`analisis_completo.py:159`). Persistencia SIN VERIFICAR. | Cualquier error devuelve None (`ai_critico.py:72-74`). Cifras que no están en el consenso (`:59-61`). | Todo error se traga. Activo solo con `AI_CRITICO=True` (`config.py:136`, default False). Una segunda llamada a la IA por análisis. |
| `services/top_picks.py:535` (`generar_texto_ia(construir_prompt_canal(top3), rol="canal")`) | `canal` | `construir_prompt_canal` (`ai_prompt_canal.py:57-91`): 3 partidos con stats, H2H, consenso y odds. Slots vacíos dicen «Sin partido». | Texto `PICK:` / `RAZÓN:` separado por `---` (`ai_prompt_canal.py:82-91`). Parseo por regex (`parsear_bloque`, `:94-104`; `parsear_respuesta_canal`, `:107-108`). | Pick: se convierte en `combinado` vía `consenso_ia.combinar_con_claude` (`top_picks.py:450-461`) y se registra en `laboratorio_pronosticos` (`top_picks.py:552-`). **La razón** se guarda en `razon_ia` (`top_picks.py:587`) y se publica en el canal (`top_picks_publicacion.py:92`). | Pick no reconocido → `indeterminado` (`consenso_ia.py:72`). Sin depuración de cifras (`depurar_cifras` no se llama en esta ruta). | `AnalisisIAError` → bloques «IA no disponible» y se publica solo con el consenso (`top_picks.py:537-542`). Si la IA devuelve menos de 3 bloques, el relleno es `pick None` (`top_picks.py:550`). |
| `services/top_picks.py:507-516` (`ia_simple_laboratorio.generar_hipotesis`) | `laboratorio` | Solo nombres de equipos y liga (`ia_simple_laboratorio.py:16-22`). | JSON `{pick, prob_local, prob_empate, prob_visitante, marcador_probable}` (`:25-50`). | `PronosticoExperimental`, variante `ia_simple`, con `prob_*` y `respuesta_cruda` (`laboratorio_pronosticos.py:327-348`; `api/models/predicciones.py:315-352`). Solo en sombra. | `ValueError` (pick, probabilidades, JSON) → rollback (`top_picks.py:521-523`). | `AnalisisIAError` o `ValueError` (`top_picks.py:521`). Cupo: `ia_partidos_top_picks` = 5 por día (`core/cuotas.py:47`; activo si `LAB_IA_SIMPLE_ACTIVA`, `top_picks.py:504`). |
| `services/agente_ciclo.py:197` (`generar = ia_simple_laboratorio.generar_hipotesis`, `:181`) | `laboratorio` | Igual que la fila anterior. Partidos próximos sin hipótesis (`:189-193`). | Igual. | Igual (`agente_ciclo.py:198-200`), con `db.commit()` por partido. | `ValueError` → rollback (`:203`). | `AnalisisIAError` o `ValueError` (`:202`). Cupos: `ia_hipotesis_ciclo`=2 y `ia_hipotesis_dia`=12 (`core/cuotas.py:45-46`). Solo corre si `LAB_IA_SIMPLE_ACTIVA` y `AGENT_IA_ACTIVA` (`agente_ciclo.py:176`). |
| `services/agent_runtime.py:315` (`generar_texto_ia_con_meta(prompt, max_tokens=700, rol="agente")`) | `agente` | Según el caso: `_prompt_redaccion` (resumen del motor), `_prompt_prediccion_ia` (`agent_runtime_prompts.py:43-49`) o `_prompt_agente` (`:188-200`). El mensaje entra redactado (`agent_runtime.py:360`), dentro de `<<<…>>>` como «solicitud no confiable» (`agent_runtime_prompts.py:200`). Incluye historial (máx. 3000, `:199`), perfil (`agent_runtime.py:307`, `agent_perfil.py:152`) y contexto de la base (`agent_runtime_prompts.py:198`). | Texto libre, o JSON de hipótesis (`agent_runtime_prompts.py:67`: pick, marcador, confianza, razón). | Mensaje del usuario en `agent_messages` (`agent_runtime.py:368`). Hipótesis en `predicciones_variantes_agente`, con `respuesta_cruda` (`agent_runtime.py:324-332`; `api/models/predicciones.py:244-267`). Tokens estimados en `registrar_tokens` (`agent_runtime.py:316`; `agent_guard.py:168-173`). | Charla con porcentajes, marcadores o promesas: se reemplaza (`agent_runtime.py:343`; `agent_guardia_chat.py`). Redacción con cifras ajenas al motor: se descarta (`agent_runtime.py:337-341`; `_redaccion_fiel`, `agent_runtime_prompts.py:173`). | `AnalisisIAError` → respuesta de reglas «La IA no está disponible…» (`agent_runtime.py:348-351`). Sin presupuesto de tokens (`agent_runtime.py:285-287`, `agent_guard.py:159-165`). |
| `services/agent_ia_herramientas.py:94` (`ai_herramientas.consultar(prompt, herramientas, rol="agente", max_tokens=700)`) | `agente` con herramientas | Igual que la fila anterior, más herramientas: `laplace_pronosticar` (`ai_herramientas.py:177-186`), `resultados_recientes` y `comparar_perfiles` (`agent_ia_herramientas.py:72-78`). | Texto final. Cada cifra debe aparecer en el resultado de una herramienta o en el mensaje (`cifras_ajenas`, `agent_ia_herramientas.py:33-58`, usado en `:101`). | Nada propio. Las herramientas no escriben. | Texto con cifras ajenas → `None` (`:102-104`). Sin herramienta usada → `None` (`:99-100`). | Excepción → `None` (`:95-97`). Si `None`, `agent_runtime.py:315` vuelve a llamar la IA (ver §4). |
| `sandbox/banco_ia.py:245` (`ProveedorReal.responder`) | `laboratorio` | Prompt de producción (`ai_prompts.construir_prompt_analisis`), sin tasas base (`banco_ia.py:159-167`). | Texto; `analizar_respuesta` (`banco_ia.py:252-279`) lo interpreta con las funciones de producción. | Solo el informe (`banco_ia.py:383-384`). Sin escritura en base (`banco_ia.py:17`). | Lo que no sea JSON o pick reconocible, marcado en `motivo`. | `ErrorProveedor` si se alcanza el tope de llamadas (`banco_ia.py:238-239`). Solo corre con `--acepto-gastar-cuota` según el encabezado (`banco_ia.py:15`). Temperatura 0,2 y `max_tokens` 800 (`banco_ia.py:245`), distinto de producción (ver §4). |

Lecturas sin llamada a la IA que cuentan para el cupo: `agent_guard.py:159-165` (tokens) y `agente_ciclo.py:183-186` (cupo por día, contado en `PronosticoExperimental` con variante `ia_simple`). `cuotas_admin.py:69` cuenta lo mismo para mostrarlo.

---

## 3. Qué se guarda y qué se descarta (resumen por tabla)

| Tabla / caché | Columna con texto o cifras de la IA | Escrito por | TTL / borrado |
|---|---|---|---|
| `analisis_individuales` | texto final, pick, confianza, `fuente` (`claude`/`python`) (`analisis_completo_persistencia.py:34-37`) | análisis completo | SIN VERIFICAR (no leído `analisis_repo`) |
| `consenso_ia_validacion` | `texto_ia`, `pick_ia`, `confianza_ia`, `score_ia` (`api/models/predicciones.py:189-200`) | `consenso_ia_repo.registrar_resultado_ia` | 12 h (`consenso_ia_repo.py:36`) |
| `predicciones_variantes_agente` | `respuesta_cruda`, `resultado_json`, `pick`, `marcador_probable`, `confianza` (`api/models/predicciones.py:257-263`) | `agent_runtime.py:324-332` | No hay TTL en el modelo. Borrado SIN VERIFICAR. |
| `pronosticos_experimentales` | `respuesta_cruda`, `pick`, `prob_local`, `prob_empate`, `prob_visitante`, `marcador_probable` (`api/models/predicciones.py:343-348`) | `laboratorio_pronosticos.registrar_ia_simple` | Sin TTL. Única por `(partido_id, variante, corte_datos_en)` (`:325`). |
| `metricas_ia_proveedor` | `proveedor`, `modelo`, `exitoso`, `latencia_ms`, `error` (sanitizado, 500 chars) (`api/models/metricas.py:23-31`; `ai_metrics.py:100-109`) | `ai_metrics.registrar_intento` | Sin TTL, sin purga en el código |
| `agent_messages` | mensaje del usuario, ya redactado (`agent_runtime.py:360`, `:368`) | agente | SIN VERIFICAR |
| `agent_uso_diario` / `uso_diario_ia_app` | tokens estimados por día (`agent_guard.py:152-173`) | agente | Diario |
| Memoria en proceso | `_FUERA_HASTA` (enfriamientos) (`ai_client.py:239`); acumulador de métricas (`ai_metrics.py:53`) | `ai_client`, `ai_metrics` | Se pierde al reiniciar |

Lo que se descarta de la salida:
- Líneas con cifras no respaldadas por el prompt (`consenso_ia.depurar_cifras`, `consenso_ia.py:143-164`). Las líneas con PICK no se descartan (`:160`). Esto solo corre en `analisis_completo.py:152`, no en el canal ni en el agente.
- Campos fuera del esquema y textos vacíos (`ai_salida.py:58-75`).
- Charla libre con porcentajes o marcadores (`agent_guardia_chat.py`, `agent_runtime.py:343`).
- Redacción con cifras ajenas (`agent_runtime.py:337-341`).

---

## 4. Huecos y riesgos (ordenados por gravedad)

1. **La IA sí produce probabilidades en el laboratorio.** `ia_simple_laboratorio.py:21` pide `prob_local`, `prob_empate` y `prob_visitante` que suman 1,00. `laboratorio_pronosticos.py:338-347` las guarda en `pronosticos_experimentales`. Esto contradice la regla «la IA explica y contrasta, nunca produce probabilidades». Atenuantes: es una variante en sombra (`laboratorio_pronosticos.py:330-333`) y `scripts/reporte_laboratorio_vivo.py:175` lo rotula como «estimación declarada». En cambio, el prompt de producción del agente (`agent_runtime_prompts.py:43-49`) no pide probabilidades y `_texto_hipotesis_ia` dice «no trae probabilidades» (`:54`). Hay dos políticas distintas para lo mismo.

2. **La razón del canal sale sin control de cifras.** `top_picks.py:551` toma `razon` de `parsear_bloque` (`ai_prompt_canal.py:101-102`) sin pasar por `depurar_cifras` ni por un esquema. Se publica en el canal (`top_picks_publicacion.py:92`). El prompt prohíbe porcentajes (`ai_prompt_canal.py:74,77`), pero no hay código que lo haga cumplir. Una RAZÓN con un porcentaje inventado llega al canal.

3. **La ruta de herramientas no respeta el enfriamiento ni el 402.** `ai_herramientas._con_proveedor` solo mira `prov.configurado()` (`ai_herramientas.py:133-134`). No consulta `_FUERA_HASTA` ni enfría ante 401/402/403/404. Un proveedor sin créditos vuelve a intentarse en cada mensaje del agente. Esto es el mismo defecto que `ai_client.py:237-239` corrigió para el resto de la cascada.

4. **Métrica con éxito falso en la ruta de herramientas.** `ai_herramientas.py:148` registra `exitoso=True` antes de mirar si el texto está vacío (`:149-150`). En `ai_client.py:288-291` una respuesta vacía cuenta como fallo. Las dos rutas no miden lo mismo en `metricas_ia_proveedor`.

5. **Posible doble llamada a la IA en un mismo turno del agente, y tokens contados una vez.** `agent_ia_herramientas.responder` devuelve `None` si no hubo herramienta (`:99-100`) después de que la IA ya respondió. `agent_runtime.py:314-315` llama otra vez con `generar_texto_ia_con_meta`. Los tokens de la primera llamada no se registran: `registrar_tokens` solo corre una vez (`agent_runtime.py:316`). SIN VERIFICAR la frecuencia real en producción.

6. **La clave de Gemini viaja en la URL.** `ai_client.py:114` pone la clave en `params`. Eso queda en la URL de cada petición. `ai_metrics.sanitizar_error` (`ai_metrics.py:56-61`) la oculta en los errores que se registran, y los logs de `ai_client` solo escriben el nombre de la excepción. **Riesgo no comprobado:** si el logger `httpx` está en INFO, httpx registra la URL completa de cada petición, con la clave. No se ejecutó para comprobarlo.

7. **Métricas escritas y nunca leídas en producción.** `metricas_ia_proveedor` se escribe (`ai_metrics.py:100-109`). Nada en `api/`, `scripts/` ni `sandbox/` la lee. `resumen_metricas` (`ai_metrics.py:114-126`) solo lo leen pruebas (`backend/tests/test_ai_metrics.py`). Cada intento abre una sesión y hace `commit` dentro de la petición de IA (`ai_metrics.py:100-109`), con escritura sincrónica dentro de una corrutina. La tabla no tiene purga. La métrica de éxito de la pregunta «¿qué proveedor falla más?» no tiene consumidor.

8. **El banco no mide la configuración de producción.** `sandbox/banco_ia.py:245` usa rol `laboratorio`, temperatura 0,2 y `max_tokens` 800. El análisis de producción usa `AI_TEMPERATURE` = 0,4 (`config.py:104`) y `max_tokens` 1024 por defecto (`services/analisis_completo.py:146`, `ai_client.py:310`). El banco también apaga las tasas base (`banco_ia.py:159-167`). Sus cifras miden un prompt y una temperatura que producción no usa.

9. **Cascada del rol `canal` sin validación de número de bloques.** `parsear_respuesta_canal` divide por `---` (`ai_prompt_canal.py:108`). Una respuesta con más o menos de 3 bloques no se detecta. Los picks se alinean por índice (`top_picks.py:546-551`).

10. **Docstrings y comentarios desactualizados.**
    - `ai_client.py:21-22` dice que OpenRouter usa `nvidia/nemotron-3-super-120b-a12b:free`. El default real es `baidu/ernie-5.5-flash-preview:free` (`config.py:75`).
    - `ai_metrics.py:4` y `:16-17` mencionan Ollama local y cuatro proveedores. Hay cinco y no hay proveedor local.
    - `ai_prompt_canal.py:1-7` habla de WF-D y de n8n, que ya no existe en el flujo.
    - `ai_client.py:64-70` y `config.py:89-91` coinciden en el orden, pero `config.py:70` dice que Groq es el más rápido «en la prueba real», una afirmación sin fecha en el código.

11. **Un proveedor con 402 cuesta una petición por mensaje en la ruta de herramientas** (ver punto 3). Ese es el riesgo del 2026-11-23 que el propio comentario de `ai_client.py:238` documenta para la cascada general.

12. **La IA puede elegir el pick final cuando el estadístico no tiene pick.** `consenso_ia.py:187`: si `cat_est` es `indeterminado`, `pick_unificado` toma `pick_claude`. El pick lo elige la IA. No es una probabilidad, pero la regla del proyecto dice que el pick sale de modelos medidos (`evidencia-historica-antes-de-promover.md`). Si el consenso es «Sin pronóstico», `analisis_completo.py:186` lo revierte; en el canal (`top_picks.py:461`) no hay esa salvaguarda explícita: SIN VERIFICAR.

13. **Validación en caché.** `analisis_completo.py:141` sirve el texto validado de otro usuario sin `depurar_cifras` ni `ai_salida`. Ese texto ya se depuró antes de guardarse (`analisis_completo.py:152` antes de `:161`), así que es correcto. Es un riesgo solo si alguna escritura futura omite el paso de depuración.

---

## 5. Lo que no pude verificar

- Tamaños reales de prompt (caracteres o tokens) por llamador. Solo hay la estimación `len//4` del banco (`sandbox/banco_ia.py:293`).
- Límites de cuota reales de cada proveedor. El código no los documenta; los comentarios son observaciones sueltas.
- Si el logger `httpx` escribe la URL con la clave de Gemini en los logs de producción (riesgo 6).
- Frecuencia real de la doble llamada del agente (riesgo 5) y del 402 en la ruta de herramientas (riesgo 3).
- Contenido de `analisis_repo.guardar_analisis_individual`, `analisis_completo_persistencia._persistir` más allá de `:31-46`, y el borrado o purga de `predicciones_variantes_agente` y `agent_messages`.
- Dónde se persiste `combinado["critico"]` (riesgo de `ai_critico`).
- Si el canal o el análisis publicado pasan alguna otra salvaguarda que no se haya leído (`top_picks.py` líneas 1-440 y 560-600 se leyeron solo parcialmente).
- `OLLAMA_LOCAL_URL` y `OLLAMA_LOCAL_MODEL`: uso real fuera de `config.py:84-85`.
- Cómo se alimenta el cupo `ia_simple` desde `cuotas_admin.py:69` por día UTC frente a `agente_ciclo.py:182` por hora de Chile (`agente_ciclo.py:182`, `_ahora`). Las dos fechas pueden no coincidir.
- Ejecución real de la cascada: no se llamó a ningún proveedor ni a la red, como se pidió.
- No se revisó `backend/agents/laplace_agents/*.py` (memoria, votos, consistencia), que no llama a la IA según la búsqueda de llamadores.

