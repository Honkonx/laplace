# Apariencia de la web y la PWA: seis estilos, dos modos y movimiento

Describe el código de hoy. Se elige desde **Apariencia** (menú del encabezado de la web y sección en Perfil de la PWA); la elección se guarda en el navegador y se aplica antes de pintar, sin parpadeo. **La interfaz es la misma en todos los estilos**: solo cambian colores, tipografía, formas (radios y sombras), ambiente y ritmo de la animación.

## Los estilos
| Estilo | Carácter | Tipografías |
|---|---|---|
| **Esmeralda** (por omisión) | Grafito con verde esmeralda; el resultado 1X2 va en azul, gris y naranja | Inter, JetBrains Mono |
| **Cancha** | Verde césped y blanco, esquinas muy redondeadas, ritmo con rebote suave | Outfit, JetBrains Mono |
| **Marcador** | Casi negro y ámbar, esquinas casi rectas, ritmo seco y rápido | Barlow Condensed, IBM Plex |
| **Laboratorio** | Técnico y sobrio, malla de fondo, ritmo contenido | IBM Plex |
| **Atardecer** | Cristal y degradados de estadio; fondo animado en oscuro | Sora, Manrope |
| **Boletín** | Editorial de datos; oscuro con los colores del logo | Archivo, IBM Plex Mono |

Cada estilo existe en **claro** y **oscuro** (12 paletas). Por omisión: **Esmeralda en oscuro**, aunque el sistema esté en claro; «Auto» y «Claro» se eligen y se recuerdan. Las tipografías de **todos** los estilos son locales (`public/fuentes/`, licencia OFL, con su texto) y el service worker las guarda: la PWA no pide nada a Google Fonts y se ve igual sin conexión.

## Cómo está hecho
- `src/lib/tema.ts`: estilo × preferencia (`auto` | `claro` | `oscuro`). Aplica tres atributos en `<html>`: `data-estilo`, `data-modo` (`light` | `dark`, ya resuelto) y `data-theme` (compatibilidad). «Auto» sigue al sistema y reacciona si este cambia. Actualiza el color de la barra del navegador. Claves: `laplace_web_*` en la web y `laplace_pwa_*` en la PWA. `index.html` repite la lista de estilos válidos para pintar sin parpadeo: se actualiza junto con `tema.ts`.
- `src/apariencia.css` (**idéntico en `frontend/` y `pwa/`**, lo vigila `comprobar_paridad_web_pwa.py`): las paletas como variables `--t-*`, la forma de cada estilo, las animaciones y las piezas de la portada. `index.css` expone las variables a Tailwind (`bg-surface`, `text-text-muted`…), por eso **ninguna pantalla lleva colores propios**: un botón sobre el acento usa `text-on-accent`, no `text-white`.
- Para añadir una paleta: un bloque `:root[data-estilo=…][data-modo=…]` en `apariencia.css` (en los dos proyectos), el estilo en `ESTILOS` y `COLOR_BARRA` de `tema.ts`, su muestra en `Apariencia.tsx`, la lista de `index.html` y la medición de contraste.

## Movimiento
Solo CSS, con `transform` y `opacity` (y el destello de los esqueletos de carga): ambiente de color que deriva despacio, barra 1X2 que se llena, esqueleto con destello, tarjetas que se revelan al hacer scroll (`animation-timeline: view()`, solo Chromium; sin ello se ven completas), destello del botón principal, pulso del interruptor automático, cascada de la tira de días, de las filas y del calendario. Cada estilo fija su ritmo con `--ease` y `--t-dur`. Todo está dentro de `prefers-reduced-motion: no-preference`: con «reducir movimiento» no hay animación.

## Piezas de la portada (iguales en la web y la PWA)
- **Tira de 10 días** (`TiraDias`): elegir un día pide sus partidos; cada día muestra cuántos hay (`GET /api/v1/web/fixtures/conteo`, solo desde la caché: nunca gasta cuota). En la web, Inicio la repite y abre Partidos con `?fecha=`.
- **Ligas plegables** (`LigaAcordeon`): bandera del país (`/banderas/*.svg`, flag-icons, MIT; si el país no se conoce no se inventa), logo de la liga y la **insignia de muestra** (amplia desde 200 pronósticos verificados, moderada desde 50, pequeña, sin muestra; siempre en texto y símbolo, nunca solo en color). La calcula el backend por liga y la entrega el catálogo (`leagues[].muestra` de `GET /api/v1/web/fixtures`): la medición histórica de la liga, que está guardada por **código** de liga (`PER1`, `CHL1`, `E0`…) y se resuelve con el mismo identificador que usa el modelo, más lo verificado en vivo por nombre. Las ligas sin modelo salen «sin muestra»; no se inventa un número.
- **Lista o tarjetas** (`FormaLista`): la lista compacta (hora de Chile, equipos, si hay pronóstico) es la de partida; «Tarjetas» muestra las tarjetas con «Analizar». Se recuerda.
- **Escudos** (`Escudo`): el logo real que entrega la fuente; si falta o no carga, un escudo genérico con la inicial y un color propio del nombre (no copia ningún escudo oficial).
- **Calendario de aciertos** (`CalendarioAciertos`, en Estadísticas): `GET /api/v1/track-record/por-dia`, solo conteos agregados por día; cada celda lleva aciertos/total y ▲ o ▼.
- **Barra lateral contraíble** (solo web): se contrae a iconos y se recuerda.

## Verificación (2026-11-30)
- Contraste de las 12 paletas con `.qa/contraste_apariencia.py` (texto 4,5:1; acentos, barras y foco 3:1): 0 incumplimientos.
- Pruebas: `tema.test.ts`, `Apariencia.test.tsx`, `portada.test.ts(x)`, `Home.test.tsx` y `hora.test.ts`.
- Recorrido real con Edge y la API simulada (`.qa/verificar_portada.py`): tira, ligas, banderas cargadas, muestra, plegado, lista y tarjetas, calendario, barra contraíble, 6 estilos × 2 modos sin desborde ni errores de consola.
- **No probado:** Safari ni Firefox, lectores de pantalla, móvil real, PWA instalada, rendimiento en dispositivos modestos ni contra un backend con datos reales (la API se simuló).
