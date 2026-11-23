# Glosario

Los términos que aparecen en la documentación y en los informes, en orden alfabético.

| Término | Significa |
|---|---|
| **1X2** | Los tres resultados de un partido: gana el local (1), empate (X) o gana el visitante (2). |
| **Ambos marcan** | Mercado de goles: probabilidad de que los dos equipos anoten. |
| **Backtest** | Repetir el pasado con el modelo para ver cómo habría funcionado, sin que vea el futuro. |
| **Bot** | La lógica interna del backend que arma un pronóstico y lo entrega: fuentes, modelos, consenso, verificación y trabajos programados. Telegram, la web y la PWA son interfaces que lo muestran. |
| **Brier** | Error cuadrático medio de las probabilidades 1X2; menor es mejor. |
| **Calibración** | Que lo que el modelo dice «55 %» ocurra cerca del 55 % de las veces. El ECE la resume en un número (menor es mejor). |
| **Confianza** | ALTA, MEDIA o BAJA según la probabilidad ponderada del pick (≥ 0,60, entre 0,50 y 0,60, por debajo). |
| **Consenso** | La combinación ponderada de los módulos (cuotas, histórico, modelo propio…) en un solo pronóstico. |
| **Cuota** | El precio que una casa pone a un resultado. En Laplace es un dato del análisis, no una oferta de apuesta. |
| **Cuotas sin margen** | Cuotas convertidas a probabilidades que suman 1, quitando el margen de la casa (método de Shin o proporcional). |
| **Dixon-Coles** | Modelo clásico de goles (Poisson con una corrección para marcadores bajos) por liga. |
| **Elo** | Sistema de ratings que sube o baja la fuerza de un equipo según el resultado y la sorpresa. |
| **IC95** | Intervalo de confianza al 95 %: el rango donde, con esa certeza, cae el valor verdadero. Con pocos partidos es ancho. |
| **Laboratorio** | Registro en vivo de los pronósticos de cada variante (con el corte de datos anterior al partido) para medirlos sobre los mismos partidos. |
| **Log loss** | Pérdida logarítmica: penaliza duro dar poca probabilidad a lo que ocurre; menor es mejor. |
| **Mercado** | Lo que implican las cuotas de las casas; la referencia más difícil de superar. |
| **Modo sombra** | Un modelo corre y se registra pero no responde ni entra al consenso, hasta tener evidencia suficiente. |
| **Nivel de evidencia** | N4 histórico y cuotas coinciden; N3 solo cuotas; N2 solo histórico; N1 histórico con un equipo sin historial; N0 sin pronóstico propio. |
| **Oráculo** | En datos inventados, la probabilidad verdadera de cada partido, que el modelo no ve. Sirve para medir cuánto se aleja de la verdad. |
| **PWA** | Aplicación web instalable en el móvil, que funciona sin conexión. |
| **Pick** | El resultado más probable según el pronóstico. |
| **Procedencia** | Si un dato es `real` o `sintetico` (inventado). Toda muestra la lleva, para no confundir una simulación con un partido. |
| **Puerta de calidad** | La regla que exige al menos dos canales independientes de datos reales para publicar un pronóstico. |
| **Reservado (tramo)** | Fechas posteriores a 2025-07-01 que solo se reportan aparte y no deciden nada, para no afinar el modelo mirando su examen. |
| **RPS** | Ranked Probability Score: como el Brier pero respeta el orden local–empate–visitante; menor es mejor. |
| **Sandbox** | El entorno simulado para repetir el pasado y entrenar con datos propios o inventados sin tocar el sistema. |
| **Tasa base** | La frecuencia de cada resultado en la liga; la referencia mínima que un modelo debe superar. |
| **Verificación** | El cierre automático de cada pronóstico con el marcador real, para medir la precisión. |
| **Walk-forward** | Evaluar cada partido usando solo lo anterior a su fecha, como en la realidad. |
