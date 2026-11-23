# Cómo funciona Laplace, de punta a punta

Laplace convierte resultados históricos, cuotas del mercado y un modelo estadístico propio en un pronóstico de fútbol que dice de dónde sale cada número, lo verifica solo cuando termina el partido y lo muestra por Telegram, un agente de chat, la web y la PWA. Aquí está el recorrido completo; cada paso enlaza al detalle.

```mermaid
flowchart LR
    F[Fuentes de datos<br/>resultados, cuotas, calendario] --> D[(Base de datos<br/>y datos locales)]
    D --> M[Modelos<br/>Dixon-Coles y modelo propio]
    D --> Q[Cuotas sin margen<br/>del mercado]
    M --> C{Consenso ponderado<br/>y puerta de calidad}
    Q --> C
    C --> P[Pronóstico<br/>con nivel de evidencia y confianza]
    P --> I[Interfaces<br/>Telegram, agente, web, PWA]
    P --> V[Cola de verificación]
    R[Resultado real] --> V
    V --> T[Precisión medida<br/>y reentrenamiento]
    T --> M
```

## 1. Las fuentes
Laplace lee resultados, calendario y cuotas de proveedores externos (APIs de fútbol, de cuotas y datos abiertos). Cada fuente tiene su cuota de uso y su licencia, y el sistema las trata así: cada respuesta informa la cuota restante, un límite agotado se avisa y ninguna fuente se consulta más de lo que su plan permite. Las claves viven en el archivo `.env`, que nunca se sube ni se muestra ([configuración](../configuracion.md), [seguridad y datos](../seguridad-y-datos.md)).
Los datos históricos y los modelos entrenados **no vienen** en el repositorio: cada instalación usa los suyos. Sin ellos el motor trabaja con las cuotas y lo dice.

## 2. Los datos
Resultados y cuotas se guardan en la base (SQLite por defecto, PostgreSQL opcional) y en archivos de datos locales. Todo instante se guarda en UTC y la hora de Chile se calcula con su zona real, con horario de verano. La memoria del modelo (estado por equipo de cada liga) se reconstruye a diario con el histórico más los resultados recientes ([memoria y fuentes](../backend/MEMORIA_Y_FUENTES_DEL_MODELO.md)).

## 3. Los modelos
- **Dixon-Coles** por liga: un modelo clásico de goles, reajustado cada semana con los resultados que el sistema recoge.
- **Modelo propio** ([modelo Laplace](../backend/MODELO_LAPLACE.md)): ratings Elo y tasas de gol con memoria, y una regresión logística jerárquica por liga. Calcula 1X2, goles esperados, marcadores, ambos marcan y más o menos goles; de estos mercados solo muestra los que superaron a la tasa base fuera de muestra.
- **Cuotas del mercado** sin margen (método de Shin): un solo canal de mercado, aunque lleguen por dos proveedores.
- **IA** (Gemini, Ollama, Groq, OpenRouter, Claude, con orden configurable): **explica y contrasta, nunca calcula las probabilidades**. Si inventa un porcentaje que no está en el cálculo, se rechaza.

## 4. El consenso y la puerta de calidad
El consenso combina módulos con pesos medidos: las cuotas y el histórico son las dos anclas; forma reciente, tabla y enfrentamientos previos pesan casi nada. Un peso 0 equivale a un módulo ausente. Un pronóstico solo se publica con al menos dos canales independientes de datos reales; si no los hay, el partido queda en «sin pronóstico propio» con sus motivos ([motor de pronóstico](../motor-de-pronostico.md)).

## 5. El pronóstico
Cada resultado trae su **nivel de evidencia** (N4 histórico y cuotas coinciden, hasta N0 sin pronóstico propio), su **confianza** (ALTA ≥ 0,60 de probabilidad ponderada, MEDIA entre 0,50 y 0,60, BAJA por debajo, calibrada con frecuencias reales) y los módulos que lo sostienen. Los modelos nuevos corren primero en **modo sombra** y solo entran al consenso con evidencia en partidos reales.

## 6. La verificación
Cada pronóstico emitido entra en una cola que lo verifica solo a la hora del partido: cierra a inicio + 140 minutos con el marcador de una fuente de resultados, reintenta si falta y deja cada caso en un estado final. Con eso se calcula la precisión real (acierto, RPS, log loss, Brier) frente a la tasa base y al mercado, con intervalos de confianza, y se alimenta el reentrenamiento semanal del modelo, que solo se promueve si pasa guardas de calidad ([verificación automática](../backend/VERIFICACION_AUTOMATICA.md)).
La referencia honesta hoy: el modelo supera a la tasa base y **no supera al mercado** donde hay cuotas.

## 7. Las interfaces
- **Bot de Telegram**: `/juegos`, `/hoy`, `/top` y `/stats` ([comandos](../telegram-y-agente.md)).
- **Agente de chat**: consulta las herramientas deportivas del backend, recuerda el contexto y deja trazadas sus acciones; funciona por Telegram (con su propio bot), la web y la PWA.
- **Web y PWA**: casi iguales ([paridad](../web/PARIDAD_WEB_PWA.md)); la PWA se instala en el móvil y funciona sin conexión.
- **API abierta del modelo**: `POST /api/v1/ml/predict`, para quien quiera usar el modelo sin Telegram ni web.

Todas consumen el mismo backend: el mismo partido produce el mismo pronóstico en cualquiera. Un coordinador operativo vigila el sistema y avisa si algo falla ([coordinador operativo](../agente/COORDINADOR_OPERATIVO.md)).

## 8. Probar sin tocar nada
El [sandbox](../../sandbox/README.md) permite repetir el pasado a ciegas, inventar ligas con verdad conocida y entrenar con datos propios sin tocar la base, el modelo vigente ni nada del sistema.

## Lo que Laplace no es
No es una casa de apuestas: no recibe dinero, no intermedia apuestas y no promete rentabilidad. Las cuotas son un dato del análisis, no una oferta. Sus números son estimaciones con incertidumbre, no certezas.
