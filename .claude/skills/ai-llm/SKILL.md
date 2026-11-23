---
name: ai-llm
description: Usar cuando se toque la IA de Laplace (services/ai_client.py, ai_prompts.py, ai_prompt_canal.py, consenso_ia.py, ia_simple_laboratorio.py o la IA del agente) para decidir proveedores, orden por rol, prompts y límites. La IA explica y contrasta, nunca produce las probabilidades.
allowed-tools: [Read, Write, Bash]
---

# IA en Laplace

## Regla de fondo
Las probabilidades salen de modelos estadísticos medidos (consenso de cuotas + Dixon-Coles entrenado + forma y tabla). La IA **explica y contrasta** el resultado; una hipótesis solo-IA se marca como experimental y vive en el laboratorio en sombra, fuera del consenso público (`.claude/rules/evidencia-historica-antes-de-promover.md`).

## Cómo se llama
- Todo pasa por `backend/api/services/ai_client.py`: REST directo con `httpx`, sin SDK de cada proveedor. Proveedores: `gemini`, `groq`, `ollama_cloud`, `openrouter` y `claude`.
- Cada llamada declara un **rol** (`bot`, `canal`, `laboratorio`, `agente`); el rol fija el orden de prueba. Se cambia con `AI_ROUTING_<ROL>` o desde `configurar`. Detalle y modelos por defecto: `docs/backend/IA_PROVEEDORES.md`.
- Si ningún proveedor responde (o no hay claves), quien llamó degrada a «solo estadístico»: nunca se inventa un resultado.
- Las claves se leen solo de `.env`; no se imprimen ni se devuelven. Las pruebas vacían las claves reales (`conftest`).

## Al escribir o cambiar un prompt
- Entrada acotada: equipos, competición y los números ya calculados; pedir una salida estructurada (JSON validable) y validarla antes de usarla (probabilidades normalizadas, claves esperadas).
- Guardar con cada respuesta el proveedor, el modelo, la versión del prompt y el texto crudo (así se puede auditar y comparar).
- Modelos «thinking» (Ollama): la respuesta útil está en `message.content`; dar margen de tokens para que el razonamiento no la agote.
- Un prompt nuevo se mide como cualquier variante: en sombra, contra la tasa base y las cuotas, con 50 partidos para explorar y 200 para proponer promoción.

## Límites y costo
Topes por minuto y por día por usuario (`AGENT_IA_MAX_*`), muestra diaria acotada del laboratorio (`LAB_IA_SIMPLE_MAX_PARTIDOS`) y cuotas de los planes gratuitos: no encadenar llamadas sin tope.

## Cuando un proveedor falla (leído en `docs/backend/IA_PROVEEDORES.md` y `ai_client.py`)
| Respuesta | Qué hace la cascada |
|---|---|
| 401, 402, 403 o 404 (clave inválida, sin créditos, sin permiso, modelo que ya no existe) | salta ese proveedor 10 minutos y sigue con el siguiente; reintentar no lo arregla |
| 429 o 5xx | reintenta una vez |
| Respuesta sin texto útil | se trata como fallo del proveedor |
| Ninguno responde | quien llamó degrada a «solo estadístico»; el coordinador lo ve como «IA apartada» (`laplace-coordinador-operativo`) |

Ollama Cloud con una clave sin créditos responde 402 con todos los modelos; en OpenRouter el modelo `:free` debe estar vigente y algunos devuelven solo `reasoning`.

## Fidelidad y seguridad del texto que escribe la IA
- **Salida estructurada** (`services/ai_salida.py`, prompt `analisis.v2-json`): JSON validado con campos exactos; el `pick` debe ser local, visitante o «Empate»; si no cumple, el análisis cae a solo estadístico (nunca se publica un pick inventado).
- **Fidelidad de cifras** (`consenso_ia.depurar_cifras`): se descarta toda línea con una cifra que no estaba en el prompt (porcentajes con tolerancia 0,6; decimales 0,06; enteros de 11 en adelante exactos).
- **Anti-inyección:** los datos externos pasan por `sanear_texto` y viajan entre `<<<DATOS … DATOS>>>` como información, no como instrucciones; todo texto de salida se escapa para HTML.
- La IA no escribe BTTS, Over/Under ni marcador: los goles salen del modelo Laplace solo si están validados.

## Cómo se prueba y se elige un proveedor
- Pruebas: proveedor simulado en el límite HTTP (401/402/429/5xx, vacío, JSON roto); conjunto dorado `backend/tests/test_ia_dorado.py` y `test_ai_salida.py`. Nunca se gasta cuota real en una prueba.
- Antes de activar un proveedor o cambiar un modelo: `python backend/scripts/evaluar_proveedores_ia.py` con lo que el agente le pide de verdad. Elección por **estabilidad, compatibilidad con el formato esperado, latencia medida y costo**, y se documenta la alternativa descartada (`elegir-con-criterio-y-documentar-la-alternativa.md`).
- Una clave pegada en un chat se considera expuesta: no se guarda, se pide revocarla (`secrets-never-revealed.md`).
