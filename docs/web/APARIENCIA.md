# Apariencia de la web y la PWA: dos estilos y dos modos

Describe el código de hoy. Se elige desde **Apariencia** (menú del encabezado de la web y sección en Perfil de la PWA); la elección se guarda en el navegador y se aplica antes de pintar, sin parpadeo.

## Las cuatro paletas
| Estilo | Claro | Oscuro |
|---|---|---|
| **Atardecer** (cristal y degradados de estadio) | «Amanecer»: lavanda y durazno, acento coral | Índigo a coral, acento solar, **fondo animado** (focos, sol bajo y estrellas) |
| **Boletín** (editorial de datos) | Papel azul pálido, cobalto y naranja | **Colores del logo:** negro, grafito y plata cromada, con destello |

Por omisión: Atardecer y el modo del sistema (`Auto`). Tipografías: Sora y Manrope (Atardecer), Archivo e IBM Plex Mono (Boletín).

## Cómo está hecho
- `src/lib/tema.ts`: estilo (`atardecer` | `boletin`) × preferencia (`auto` | `claro` | `oscuro`). Aplica tres atributos en `<html>`: `data-estilo`, `data-modo` (`light` | `dark`, ya resuelto) y `data-theme` (compatibilidad). «Auto» sigue al sistema y reacciona si este cambia. Actualiza el color de la barra del navegador. Claves de almacenamiento: `laplace_web_*` en la web y `laplace_pwa_*` en la PWA.
- `src/apariencia.css` (**idéntico en `frontend/` y `pwa/`**): las cuatro paletas como variables `--t-*`, la forma de cada estilo (radios, sombras, cristal) y la suavidad: transiciones de 260 ms con una sola curva, fundido de 450 ms al cambiar de paleta y entrada de pantallas con ascenso y cascada. `index.css` expone las variables a Tailwind (`bg-surface`, `text-text-muted`…), por eso **ninguna pantalla lleva colores propios**: un botón sobre el acento usa `text-on-accent`, no `text-white`.
- `components/Apariencia.tsx` (selector) y `components/FondoAtardecer.tsx` (fondo: solo con Atardecer oscuro; se detiene con la pestaña oculta y, con «reducir movimiento», pinta un cuadro).
- Para añadir una paleta: un bloque `:root[data-estilo=…][data-modo=…]` en `apariencia.css` (en los dos proyectos), su color en `COLOR_BARRA` de `tema.ts` y su fila en `.qa/contraste_paletas.py`.

## Verificación (2026-11-17)
- Contraste medido contra AA con `.qa/contraste_paletas.py`: texto 4,5:1 y acentos 3:1, en las cuatro paletas, 0 por debajo.
- Pruebas: `tema.test.ts`, `Apariencia.test.tsx` y `hora.test.ts` en las dos aplicaciones.
- Recorrido real con Edge contra un backend aislado (`.qa/capturas_apariencia.py`): cuatro paletas × cuatro pantallas, escritorio y teléfono, sin errores ni desborde; el selector cambia, persiste tras recargar y el fondo animado aparece y desaparece según la paleta.
- **No probado:** contraste de cada pantalla con una herramienta automática, lectores de pantalla, móvil real ni rendimiento del fondo animado en dispositivos modestos.

## Otros arreglos de la misma tanda
La hora de un partido se muestra en hora de Chile con su zona real (`lib/hora.ts`), no en ISO UTC; la PWA muestra la inicial cuando un escudo no carga (como la web).
