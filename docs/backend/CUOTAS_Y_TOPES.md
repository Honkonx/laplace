# Cuotas y topes de consumo

Cuánto puede gastar el sistema de cada fuente externa y cuántos partidos analiza solo. Muchos planes de las fuentes son mensuales y no cobran por consumo, así que quien administra una instalación puede subir un tope o dejarlo sin límite.

## Cómo se decide el valor de un tope
Un único registro (`backend/api/core/cuotas.py`) lo resuelve así, de mayor a menor prioridad:
1. **El ajuste guardado** por quien administra (se guarda en la base y vale en el siguiente trabajo, sin reiniciar).
2. **La variable de entorno o el campo de configuración que ya existía** (por ejemplo `LAPLACE_COLECTOR_MAX_PETICIONES_DIA` o `AGENTE_CICLO_IA_POR_DIA`): sigue valiendo como valor por defecto.
3. **El valor por defecto del código.**

Para ver cada tope con su valor vigente, de dónde sale y lo gastado hoy: `laplace cuotas`.

## Cómo ajustarlo
- **Terminal:** `laplace cuotas fijar <tope> <N|sin-limite> [--confirmo]` y `laplace cuotas restablecer [tope]`. Funciona aunque el backend esté apagado. Ayuda con ejemplos: `laplace cuotas ayuda`.
- **Dashboard (web y PWA, solo administradores):** pantalla «Automático», tabla «Cuotas y topes»: valores de ejemplo, otro valor, «sin límite» (con confirmación) y volver al valor por defecto.
- **API (solo administradores):** `GET` y `POST /api/v1/ops/cuotas`.

## «Sin límite»
Quita el freno del propio sistema para esa fuente, nada más. **Siguen activos** los avisos de cuota baja o agotada del coordinador, el apartado por horas de un proveedor que responde 402, 401, 403 o 404, y los circuit breakers. Pide confirmación explícita: usarlo con un plan que cobra por consumo puede gastar de más.

## Qué topes hay
Los de las peticiones a las fuentes (cuotas de la liga, tablas de posiciones, resultados, verificador, referencia de API-Football), los de la IA (hipótesis por día y por ciclo, partidos con IA en Top Picks) y el del bot (partidos que analiza al día). La lista vigente y sus unidades salen de `laplace cuotas`, no de este documento.

## Qué no cambia con estos topes
La IA simple y la referencia de API-Football son solo referencias y nunca pesan en el consenso, tengan el tope que tengan. Un tope de cero apaga esa fuente sin tocar nada más.
