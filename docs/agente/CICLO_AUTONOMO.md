# Ciclo autónomo del agente

Describe el código de hoy. El agente orquesta, cada 30 minutos, todo lo que Laplace hace solo: reparte el trabajo entre el bot, el modelo y la IA, vigila el resultado de cada etapa y lo guarda como memoria. Código: `backend/api/services/agente_ciclo.py` y `task_orchestrator.ciclo_agente`; trabajo programado `ciclo_agente` (más `ciclo_agente_arranque`, 150 s después de encender).

## Qué hace en cada ciclo
| Etapa | Quién trabaja | Qué pasa |
|---|---|---|
| 1. descubrir | bot (solo lectura) | cuenta los partidos programados de hoy, mañana y pasado que el bot ya conoce; avisa si falta mañana. No gasta cuota |
| 2. pronosticar | bot y modelo | `laboratorio_pronosticos.registrar_proximos`: pronostica y guarda lo que falta (modelo propio y Dixon-Coles); idempotente |
| 3. analizar_ia | IA por API | hipótesis de los próximos partidos que el modelo cubre y aún no tienen la suya; se guardan en sombra para compararlas luego con el resultado. Tope `AGENTE_CICLO_IA_POR_CICLO` (2) y `AGENTE_CICLO_IA_POR_DIA` (12) |
| 4. verificar | bot y fuentes | busca el resultado de lo que ya terminó y califica todo lo enlazado: bot, modelo e IA contra el resultado real |
| 5. seguir | modelo | reconstruye el estado por equipo cada `AGENTE_CICLO_SEGUIR_HORAS` (6) horas; es lo más pesado |

Cada etapa es una **tarea persistente** del orquestador (`ciclo.etapa`, hija de la tarea madre `agent.ciclo`), con su estado, sus eventos (`ciclo.iniciado`, `ciclo.delegada` ×5, `ciclo.terminado`) y su tiempo máximo. **Una etapa que falla no detiene a las siguientes.** Todas son idempotentes: si el planificador clásico ya las corrió, no duplican.

## Cómo vigila
`evaluar_ciclo` (función pura) mira lo que salió de cada etapa y da `ok`, `parcial` (hay problemas, como «no hay partidos conocidos para mañana», verificaciones atrasadas o la IA sin responder) o `fallo` (una etapa dio error). El resultado se guarda en `ops_estado` (clave `ciclo`) y el **coordinador** avisa por Telegram: crítico si falló, aviso si vio problemas y aviso si pasan más de `AGENTE_CICLO_MAX_SIN_CICLO_MIN` (180) minutos sin un ciclo. En pausa (modo automático) no se avisa del ciclo.

## Qué guarda como memoria
Un registro por día en la memoria del agente (`AgentMemory`, ámbito `sistema`, tipo `ciclo`, clave `ciclo:AAAA-MM-DD`): el último resumen («Ciclo de las 12:00: 11 partidos conocidos en 6 ligas; 3 pronósticos nuevos del modelo; 2 hipótesis de IA; 4 resultados verificados — estado ok») y los totales del día en `metadata_json`. Lo que el bot, el modelo y la IA dijeron de cada partido queda en el laboratorio de pronósticos y se compara con el resultado al verificar.

## Límites (a propósito)
- Los pronósticos de la IA **nunca entran al consenso**: la IA explica y contrasta, no produce las probabilidades.
- El ciclo **no gasta cuota de las fuentes de datos**: colectar resultados y refrescar cuotas siguen pidiendo permiso o corriendo por su horario.
- Se pausa con el modo automático (`modo_automatico.py`) como todos los trabajos que producen algo.
- Se apaga con `AGENTE_CICLO_ACTIVO=false`.
- **Los tipos de tarea del ciclo son internos** (`TASK_KINDS_INTERNOS`: `agent.ciclo`, `ciclo.etapa`): ni `crear_tarea` ni `POST /api/v1/agent/tasks` los aceptan, ni siquiera de un administrador, y una etapa solo se ejecuta si la tarea es del usuario del sistema (`sistema:agente`). Hallazgo de la revisión de seguridad automática del 2026-11-17; cubierto por pruebas.

## Cómo se verifica
`backend/tests/test_agente_ciclo.py` (cada etapa, los topes de IA, la memoria, el recorrido por el orquestador con una etapa que falla a propósito y los avisos del coordinador). Probado en el backend real aislado: el ciclo de arranque corrió solo y dejó `estado parcial` por un problema real que detectó él mismo; reconstruyó el estado de 49 ligas. **No probado:** la IA con un proveedor real (estaba apagada en el entorno de prueba), una semana de ciclos seguidos ni el aviso por Telegram real.
