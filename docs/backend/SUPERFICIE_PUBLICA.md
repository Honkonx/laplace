# Superficie pública del backend y del agente

Describe el código de hoy. Lista cada ruta que se puede llamar **sin sesión** y por qué lo es. La vigila `backend/tests/test_superficie_publica.py` contra `backend/tests/superficie_publica.json` (generado por `python backend/scripts/generar_superficie.py`): una ruta nueva, una que cambia de tipo, una pública sin límite de peticiones o una pública que no figure aquí hace fallar la suite.

## Tipos
| Tipo | Qué exige |
|---|---|
| `publica` | nada |
| `publica_con_sesion_opcional` | nada, pero muestra más a quien tiene sesión |
| `sesion` | JWT de una cuenta |
| `sesion_con_plan` | JWT y plan pro, max o administrador (se comprueba dentro de la ruta) |
| `admin` | JWT con rol de administrador |
| `clave_interna_ml` | cabecera `x-laplace-ml-key` (llamadores de confianza del modelo; sin la clave configurada, 404) |
| `clave_de_la_app` | cabecera `x-kairos-key` (clave de una aplicación cliente retirada; ninguna ruta viva la usa) |

## Rutas públicas y su justificación
Toda ruta pública tiene límite de peticiones por dirección (`@limitar`) salvo las que solo devuelven una constante.

| Ruta | Por qué es pública | Límite |
|---|---|---|
| `POST /api/v1/auth/login` y `POST /api/v1/auth/registro` | son la entrada a la cuenta | 5 por minuto |
| `GET /api/v1/web/fixtures` | el catálogo de partidos de la web; solo las fechas de 3 días atrás a 14 adelante pueden consultar fuentes externas, el resto se sirve de la caché | 60 por minuto |
| `GET /api/v1/web/fixtures/conteo` | cuántos partidos hay por día (total y de ligas relevantes) para la tira de fechas; lee **solo la caché**: nunca consulta fuentes ni gasta cuota (hasta 14 días) | 60 por minuto |
| `GET /api/v1/partidos` | el calendario de la PWA y las herramientas del agente; misma ventana de fechas que el catálogo | 60 por minuto |
| `GET /api/v1/partidos/pronosticables` | qué partidos tienen pronóstico propio; solo lee la caché | 60 por minuto |
| `GET /api/v1/web/top-picks` | los picks ya publicados (también salen en el canal público); nunca genera nada | 60 por minuto |
| `GET /api/v1/web/partidos/{partido_id}/lecturas` | las lecturas guardadas de un partido: antes del final solo las ve un administrador, el público las ve al terminar y las referencias de terceros nunca | 60 por minuto |
| `GET /api/v1/ligas/{liga_slug}` | la tabla de una liga con los resultados propios, sin simular ni gastar cuota; admite `?temporada=` | 60 por minuto |
| `GET /api/v1/simulador` | qué ligas se pueden simular y desde qué plan (solo información; el cálculo, `GET /api/v1/simulador/{liga_slug}`, exige sesión y plan) | 30 por minuto |
| `GET /api/v1/track-record` y `GET /api/v1/track-record/transparencia` | el registro público de aciertos con su intervalo de error: la honestidad del producto | 60 y 30 por minuto |
| `GET /api/v1/track-record/por-dia` | aciertos por día de los últimos 30 días (hasta 120) para el calendario de Estadísticas; solo conteos agregados, nunca partidos sueltos | 30 por minuto |
| `GET /api/v1/track-record/por-liga` y `GET /api/v1/track-record/calibracion` | acierto por liga y calibración con su n y su intervalo, «en vivo» e «histórico» por separado; solo agregados, nunca partidos sueltos (plan B, UI-6) | 30 por minuto |
| `GET /api/v1/ml/equipo/{liga}/{equipo}` | lo que el modelo sabe de un equipo | 60 por minuto |
| `GET /api/v1/ml/modelo` y `GET /api/v1/ml/health` | ficha y estado del modelo propio | 60 por minuto |
| `POST /api/v1/ml/predict` | la API abierta del modelo: no guarda nada (`partido_id` se fuerza a vacío) y no gasta cuota de fuentes. **Decisión vigente: se queda abierta.** Es un cálculo local del modelo propio, sin costo de fuentes y sin escritura (el canal `http` no registra nada), y la usa el agente y las herramientas de IAs externas; lo que se cobra por plan es el análisis completo. Alternativa descartada: exigir sesión o plan (rompe el contrato `ml-1` y al agente sin proteger nada que cueste). Cambiaría con abuso medido o si se cobrara solo el modelo. Fijado por `backend/tests/test_ml_predict_abierto.py` | 120 por minuto |
| `GET /api/v1/ml/tools` | la definición fija de la herramienta del modelo para IAs externas | constante |
| `GET /health` (backend) | estado del servicio, de la cola de verificación, del esquema y de los pesos del consenso; sin secretos ni rutas | 120 por minuto |
| `GET /api/v1/health`, `GET /capabilities` (backend) | constantes | constante |
| `GET /dependencies/agent` | si el agente responde (consulta solo la dirección configurada, nunca una dada por quien llama) | 30 por minuto |
| `GET /health`, `GET /capabilities` (agente) | constantes del servicio del agente | constante |
| `GET /dependencies/sports` (agente) | si el backend deportivo responde (solo la dirección configurada) | 30 por minuto |

## Lo que no es público (y se vigila)
`POST /api/v1/analisis` y `GET /api/v1/analisis/{partido_id}` son de administradores; todo `/api/v1/admin`, `/scheduler`, `/resultados` y las rutas de `ml` que escriben o gastan (`/api/v2/ml/*`, `/api/v1/ml/predict/interno`) exigen administrador o la clave interna; todo el agente de chat exige sesión.

## Qué se corrigió al fijarla
- `POST /api/v1/analisis` era público y escribía en la base por defecto (se podían sembrar análisis inventados); `GET /api/v1/analisis/{id}` entregaba el consenso guardado. Ahora son de administradores (ningún cliente vivo las usaba).
- `GET /api/v1/partidos` y `GET /api/v1/web/fixtures` consultaban las fuentes de pago para cualquier fecha y no tenían límite: ahora solo lo hacen dentro de la ventana de fechas cercanas y tienen límite.
- `GET /health`, `track-record`, `transparencia`, `top-picks`, `pronosticables`, `ml/modelo`, `ml/health` y `dependencies/*` no tenían límite de peticiones.
