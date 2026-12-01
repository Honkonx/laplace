# Frontend (la web y su dashboard de administración)

Describe el código de hoy. «Frontend» es `frontend/`: una sola aplicación (React + Vite) que incluye las pantallas públicas y, para quien entra con rol de administrador, el dashboard de administración. No hay una web y un dashboard aparte. La PWA (`pwa/`) es otra aplicación, pensada para el móvil, con el mismo backend y la misma apariencia (`APARIENCIA.md`).

## Armazón (igual que el boceto)
- **Escritorio:** barra lateral fija con los grupos *principal* (Inicio, Partidos, Ligas, Laplace, Temporadas, Estadísticas), *Mi cuenta* (Seguidos, Historial, Ajustes) y *Administración* (Automático y Administración; solo si el rol es administrador), la cuenta y el plan abajo, y un encabezado con el título de la sección, el chip del modo automático (administradores) y el selector de apariencia.
- **Móvil:** barra inferior con cinco secciones (Inicio, Partidos, Ligas, Laplace, Más); «Más» lista el resto.
- Cada pantalla entra con un leve ascenso; un solo `h1` por pantalla (el título del encabezado es un párrafo).

## Pantallas y de dónde sacan los datos (todo real; nada de ejemplo)
| Ruta | Pantalla | Datos |
|---|---|---|
| `/` | Inicio: partidos de hoy, indicadores, acierto real con intervalo, ligas | `/api/v1/web/fixtures`, `/api/v1/simulador`, `/api/v1/track-record/transparencia`, y `/api/v1/ops/automatico` si es administrador |
| `/partidos` | Catálogo por fecha, liga y búsqueda; pedir el pronóstico (con sesión). Cada partido pertenece al día de Chile de su inicio | `/api/v1/web/fixtures`, `/api/v1/prediccion-web` |
| `/partido/:id` | Detalle: lo que se guardó del partido (modelo, bot e IA) y quién acertó. **Antes de que termine, solo el administrador ve las lecturas** (son el pronóstico con cuota por plan); el público ve cuántas hay y las ve al terminar. Las referencias de terceros solo las ve el administrador. Lo guardado con el motor anterior al corte de calidad se rotula y no cuenta | `/api/v1/web/partidos/{id}/lecturas` |
| `/ligas`, `/liga/:slug` | Las ligas con modelo propio y la tabla de cada una, con selector de temporada (`?temporada=2024/2025`; de una pasada no se enlaza a la memoria del equipo) | `/api/v1/simulador` y `/api/v1/ligas/{slug}` (tabla de los resultados propios; sin simular) |
| `/equipo/:codigo/:equipo` | Lo que el modelo sabe de un equipo: rating, goles, forma y fiabilidad | `/api/v1/ml/equipo/{codigo}/{equipo}` |
| `/temporadas` | Puntos de la liga elegida con selector de temporada («Así va» / «Así terminó») y simulador de la temporada en curso (planes Pro y Max y administradores) | `/api/v1/ligas/{slug}` y `/api/v1/simulador/{slug}` |
| `/agente` | Laplace, el asistente; los administradores ven además qué delegó el agente en el último ciclo, etapa por etapa | agente y `/api/v1/ops/automatico` |
| `/estado` | Estadísticas: tarjetas con regla del intervalo del 95 %, curva de abstención como gráfico (los números, en un desplegable) y el historial del pick final | `/api/v1/track-record` y `/transparencia` |
| `/seguimientos`, `/historial` | «Lo que sigues»: una tarjeta por liga y equipo con «Dejar de seguir», avisos y perfil; el historial con la tarjeta de acierto de la persona | cuenta |
| `/ajustes` | Apariencia, cuenta y plan | navegador y cuenta |
| `/automatico` (administrador) | Modo automático, recorrido, último ciclo del agente, cuotas, fuentes y avisos | `/api/v1/ops/*` |
| `/admin` (administrador) | Usuarios, códigos, trabajos, conexiones, IA, historial de planes e intentos de acceso | `/api/v1/admin/*` |
| `/simulador` | Redirige a `/temporadas` | — |

## Todavía distinto del boceto (por falta de datos en la API, no de pantalla)
- **Estadísticas «por liga»** y el **gráfico de calibración**: la API pública no entrega el acierto por liga ni los tramos de calibración; no se inventan. Hace falta un endpoint que los calcule de los pronósticos verificados.
- Las tarjetas de **Seguidos** no llevan escudo ni enlace a la liga o el equipo: el seguimiento guarda solo el nombre.
- Las tarjetas del **Historial** no enlazan al detalle del partido: `/api/v1/web/history` no devuelve el id del partido.

## La PWA
Misma API y mismos estilos, con su barra inferior. Tiene Ligas, Liga (con selector de temporada), Equipo, el detalle de partido y las Estadísticas con el mismo gráfico (las mismas pantallas, con el enlace «Ver detalle» en cada partido del Inicio) y el acceso a Ligas desde el Simulador. No tiene la barra lateral ni el panel de orquestación (es una app de móvil, y el panel es de administradores).

## Verificado (evidencia histórica: 2026-11-17)

Esta evidencia es fechada y no certifica los cambios posteriores. El plan de modo automático del
2026-11-24 deja parcial la verificación visual del panel Automático/CuotasTopes; no consta aquí
un recorrido visual posterior que cierre esa salvedad. Revisar el estado y evidencia en el plan
antes de presentar la interfaz actual como verificada de extremo a extremo.
Pruebas del frontend (`pnpm test`): armazón, Inicio, Ligas, Liga, Equipo, Partido, Orquestación y Temporadas con sus estados vacío, cargando y error; la PWA corre las de Ligas, Liga, Equipo y Partido. Recorrido real con Edge (167 comprobaciones: cuatro paletas, escritorio y teléfono, barra lateral, sin errores ni desbordes), con datos reales de una copia de la base. Detalle de partido y orquestación: 72 comprobaciones; PWA en teléfono: 37. Estadísticas, Seguidos, Historial y selector de temporadas: 120 comprobaciones en cuatro paletas, escritorio y teléfono, frontend y PWA (la Premier 2024/25 y 2023/24 coinciden con la realidad: Liverpool 84, Arsenal 74, Southampton 12; City 91, Arsenal 89, Sheffield Utd 16). **No probado:** lectores de pantalla ni móvil real.
