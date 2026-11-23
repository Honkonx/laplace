# Paridad web ↔ PWA

**Regla:** la web (`frontend/`) y la PWA (`pwa/`) son casi iguales: mismas pantallas, mismas reglas de acceso, mismos textos y mismas llamadas a la API. Solo cambia lo propio de una PWA (instalable, funciona sin conexión, barra inferior). Una funcionalidad nueva se hace en las dos a la vez; si una se queda atrás, se anota aquí como brecha. Telegram, la web y la PWA dan el mismo resultado porque consumen el mismo backend.

## Igual en las dos
Entrar y registrarse (términos aceptados por la persona, códigos de activación, rol), inicio, ligas, liga, equipo y detalle de partido, simulador (acceso por plan, ligas disponibles, rango de puntos, fecha de los datos), historial y precisión, estado y transparencia (incluido el bloque «Modelo propio: métricas con intervalo»), seguimientos, el agente en su versión básica y la ruta inexistente. Mismas llamadas, mismos mensajes. El selector de apariencia es el mismo (`apariencia.css`, ver `APARIENCIA.md`).
El botón «Descargar CSV» de **Estadísticas** también es el mismo: baja `GET /api/v1/track-record/pronosticos.csv` (los últimos 1.000 pronósticos del modelo propio ya verificados, sin cuotas) y **pide sesión**; sin ella queda deshabilitado.

## Diferencias que se mantienen
| Solo en la web | Solo en la PWA |
|---|---|
| Barra lateral y las pantallas Inicio, Ajustes, Más y Automático (ver `FRONTEND.md`) | Calendario, Top Picks y Perfil (instalación y modo sin conexión) |
| Administración completa (`/admin`: usuarios, códigos, trabajos, conexiones y proveedores de IA, historial de planes, intentos de acceso) | Pantalla `Sistema` (`/sistema`, enlace en Perfil para administradores) |
| Agente completo: sesiones, memoria, aprobaciones, tareas, capacidades, uso y feedback | Conversación básica con el agente |

La administración puede quedar solo en la web: es de un administrador en su escritorio.

## Guarda automática de paridad
Seis archivos están copiados entre `frontend/src` y `pwa/src`: `pages/Ligas`, `pages/Liga`, `pages/Equipo`, `pages/Partido`, `components/Transparencia` y `components/SelectorTemporada`.
`backend/scripts/comprobar_paridad_web_pwa.py` normaliza cada par (sin `import`, sin el contenido de `className`, espacios colapsados) y guarda una huella de la diferencia en `backend/tests/paridad_web_pwa_base.json`. `backend/tests/test_paridad_web_pwa.py` falla si esa huella cambia, es decir, si alguien edita una sola de las dos copias.
- `pages/Partido.tsx` difiere en pocas líneas, todas rutas de enlace, porque la PWA tiene otra tabla de rutas.
- Si el cambio es intencional (en una copia o en las dos): `python backend/scripts/comprobar_paridad_web_pwa.py --actualizar` y se revisa el diff del JSON.
- Alcance: solo estos seis archivos. Una pantalla nueva copiada se añade a `PARES` en el script.
