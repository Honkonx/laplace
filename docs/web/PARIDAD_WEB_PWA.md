# Paridad web ↔ PWA

**Regla:** la PWA (`pwa/`) es **la misma aplicación que la web** (`frontend/`), adaptada al teléfono Android: mismas pantallas, mismas reglas de acceso, mismos textos, mismas llamadas a la API y mismos estilos. Lo único propio de la PWA es lo que la hace una PWA (instalable, funciona sin conexión), el armazón para el teléfono y unas pantallas exclusivas.

## Qué es igual
Todas las pantallas, componentes, la capa de API (`lib/api/`), `lib/` y sus pruebas: Inicio, Partidos, Ligas, Liga, Equipo, Partido, Temporadas, Agente completo (conversaciones, memoria, aprobaciones, tareas, capacidades, uso), Estadísticas (con calendario de aciertos y descarga de CSV), Historial, Seguimientos, Ajustes, Automático, Administración (usuarios, códigos, trabajos, conexiones, proveedores de IA, historial de planes, intentos de acceso), Cuenta y Más. También los seis estilos en claro y oscuro (`APARIENCIA.md`), la sesión (mismas claves `laplace_web_*`; la web y la PWA viven en orígenes distintos, así que no se mezclan) y el CSS compartido (`apariencia.css`, idéntico).

## Qué cambia en la PWA
| Pieza | Web (escritorio) | PWA (Android) |
|---|---|---|
| Navegación | barra lateral contraíble y, en pantallas estrechas, barra inferior | barra inferior de 5 destinos (Inicio, Partidos, Ligas, Laplace, Más); lo demás, en **Más**. La barra lateral aparece solo en tabletas y escritorio (≥ 768 px) |
| Zona segura del teléfono | — | cabecera y barra inferior respetan la muesca y el indicador de inicio (`env(safe-area-inset-*)`) |
| Aviso de modo automático | texto y punto | en pantallas de hasta 440 px, solo el punto (el texto queda para lectores de pantalla) |
| Servidor | el mismo del backend (9001) | busca el backend en el mismo host y 9001 (`pwa.` → `web.` en producción) |
| Instalación y sin conexión | — | manifiesto, service worker y pantalla de Perfil |
| Pantallas exclusivas | — | **Calendario**, **Top Picks**, **Perfil e instalación** y **Sistema** (administradores), todas en «Más», más la tarjeta de Telegram |

## Guarda automática de paridad
`backend/scripts/comprobar_paridad_web_pwa.py` toma **todo archivo de `src/` que existe en las dos aplicaciones** (pantallas, componentes, `lib`, capa de API, pruebas, armazón y estilos), normaliza cada par (sin `import`, sin el contenido de `className`, espacios colapsados) y guarda una huella de la diferencia en `backend/tests/paridad_web_pwa_base.json`. `backend/tests/test_paridad_web_pwa.py` falla si cambia la huella de algún par: es decir, si alguien edita **una sola** de las dos copias.
- Hoy casi todos los pares son idénticos (diferencia 0). Difieren, a propósito: `lib/api/cliente.ts` (resolución del servidor), `lib/tema*.ts` (claves del tema), `lib/registrarServiceWorker.ts` (un comentario), `App.tsx` (rutas exclusivas), `components/Layout.tsx` (zona segura y títulos), `pages/Mas.tsx` (entradas exclusivas), `index.css` y las pruebas ligadas a esas piezas.
- Si el cambio es intencional (en una copia o en las dos): `python backend/scripts/comprobar_paridad_web_pwa.py --actualizar` y se revisa el diff del JSON.
- Una pantalla o pieza nueva que va en las dos se copia a las dos en la misma ronda; la lista de pares se calcula sola.

## Verificación (2026-11-30)
- Pruebas: web 211 y PWA 222 (la PWA corre las mismas que la web más las propias).
- Recorrido real con Edge contra el build servido en 9004: las 18 rutas a 360 y 390 px, como invitado y como administrador (sesión de prueba sobre una copia de la base): contenido, sin desborde horizontal, sin errores de consola, barra inferior con áreas táctiles ≥ 44 px y «Más» con acceso a todo. 228 de 228 comprobaciones.
- **No probado:** un teléfono Android físico, la instalación como app, el modo sin conexión real, Safari, Firefox, lectores de pantalla ni el chat con una IA real (las claves estaban vacías).
