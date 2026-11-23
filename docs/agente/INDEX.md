# docs/agente/ — El agente de Laplace

El agente corre como proceso aparte (`backend.api.agent_main`, puerto 9100) y consulta al bot por HTTP.

| Archivo | Qué contiene |
|---|---|
| [`RUNTIME.md`](RUNTIME.md) | Cómo corre: proceso, modos, tareas y reglas locales |
| [`CONTROL_PLANE.md`](CONTROL_PLANE.md) | Estado, permisos y control del agente |
| [`HERRAMIENTAS.md`](HERRAMIENTAS.md) | Herramientas que puede invocar |
| [`TELEGRAM.md`](TELEGRAM.md) | El bot de Telegram del agente |
| [`MEMORIA_BUSQUEDA_APRENDIZAJE.md`](MEMORIA_BUSQUEDA_APRENDIZAJE.md) | Memoria, búsqueda y aprendizaje controlado |
| [`FLUJO_DEPORTIVO_INVOCABLE.md`](FLUJO_DEPORTIVO_INVOCABLE.md) | Cómo el agente pide un pronóstico al bot deportivo |
| [`PUENTE_LABORATORIO_PRONOSTICOS.md`](PUENTE_LABORATORIO_PRONOSTICOS.md) | Relación entre el agente y el laboratorio de pronósticos |
- Coordinador operativo (2026-11-14): [`COORDINADOR_OPERATIVO.md`](COORDINADOR_OPERATIVO.md): vigila al backend desde el agente, avisa por Telegram (críticos al instante, avisos de día), acciones seguras y permisos con botones, `/sistema` y pantalla «Sistema».
| [`CICLO_AUTONOMO.md`](CICLO_AUTONOMO.md) | El ciclo que el agente orquesta cada 30 minutos: descubrir, pronosticar, analizar con IA, verificar, seguir y guardar memoria |
