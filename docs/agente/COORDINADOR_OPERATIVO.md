# Coordinador operativo

Describe el código de hoy. Un proceso aparte (el servicio del agente) vigila al backend y al modelo cada 60 s y avisa al administrador por Telegram cuando algo se cae, se acaba una cuota o un trabajo deja de correr. Decide con reglas en código; la IA no interviene.

## Piezas
- **Señales** (`services/ops_senales.py`, backend): `GET /api/v1/ops/senales` (administrador, solo lectura) junta latido, trabajos programados, cola de verificación, cuotas restantes, salud de fuentes, circuitos abiertos, proveedores de IA apartados, deriva y cadena del modelo, disco y tamaño de la base. Las cuotas se leen de las cabeceras de las respuestas que el bot ya hace (`get_con_reintento_429`, `cuerpo_api_football`): ninguna petición nueva. Un 429 marca la fuente como agotada.
- **Latido:** el backend escribe una marca por minuto (`ops_estado`); si faltan 5 min el coordinador lo declara caído. La deriva y la cadena de sellos se calculan cada hora y se leen guardadas.
- **Reglas** (`services/ops_coordinador.evaluar`, función pura): señales → hallazgos con nivel y acción posible. Umbrales en `OPS_*` (`core/config.py`): cuota 20 % aviso y 5 % crítico, latido 300 s, 5 y 20 verificaciones atrasadas, disco 5 y 2 GB.
- **Eventos** (`ops_eventos`, migración `e1a3c5e7a9b4`): uno por situación; se abre, se cuenta, y se resuelve tras 2 ciclos sanos (no por un parpadeo). Reabrir crea un evento nuevo.
- **Avisos** (Telegram, bot del agente, a `SPORTS_ADMIN_ID`): lo crítico al instante y también de noche; los avisos agrupados y solo de día (silencio 23:00–08:00, hora de Chile); sin repetir (crítico cada 6 h, aviso cada 24 h); un «volvió a la normalidad» al resolverse; un resumen corto al día (si un día no llega, eso es la alarma).
- **Acciones:** seguras y solas (`reintentar-verificacion`, `refrescar-fuentes`, `limpiar-enfriamiento-ia`; enfriamiento de 30 min, registradas en el evento); con permiso (`colectar-resultados`, `reajustar-modelos`: gastan cuota o cambian datos) con botones «Sí, hazlo / No»; sin respuesta en 12 h se cancelan; el doble clic no ejecuta dos veces. Nunca solas: borrar datos, mover la base, publicar, subir commits.
- **Dónde preguntar:** `/sistema` (administrador) y «¿cómo va el sistema?» en el chat del agente (solo administradores; contesta con lo medido). Pantalla «Sistema» en la web (sección admin) y en la PWA (`/sistema`, enlace en Perfil para administradores), de solo lectura.

## Arranque
`agent_main.lifespan` lanza `ops_coordinador.bucle()` si `OPS_COORDINADOR=true` (por defecto sí; las pruebas lo apagan). El backend registra los trabajos `ops_latido` (cada minuto) y `ops_revision_modelo` (cada hora y al arrancar).

## Medido el 2026-11-14 contra la base real (copia) y el backend en marcha
El coordinador leyó las señales por HTTP con la clave de servicio y abrió 5 eventos reales: `wfe_resultados` sin correr hace 19 h, `verificar_partidos` hace 2 h, `wfd_top_picks` hace 47 días, `refresco_cuotas` y `colector_resultados` atrasados. Lo normal en un backend que no corre las 24 h: el aviso es correcto, no un falso positivo.

## Modo automático (interruptor maestro)
`services/modo_automatico.py` + `GET/POST /api/v1/ops/automatico` (solo administrador) + panel «Modo automático» en la pantalla Sistema de la web y de la PWA. **Activo** (por defecto): el sistema ve ligas y partidos (colector y Top Picks), pronostica y guarda (laboratorio, cuotas), verifica y compara con el resultado, sigue equipos y ligas (estado vivo del modelo) y aprende (reentreno, reajuste, informe semanal). **En pausa:** los 17 trabajos programados que producen o gastan algo no hacen nada; siguen el latido, la revisión del modelo, la limpieza de trabajos colgados y la purga, y el coordinador avisa de la pausa en vez de «trabajos atrasados». Pausar no borra nada; quedan guardados quién, cuándo y por qué. Si el estado no se puede leer, el sistema sigue activo. Pausar pide confirmación; reanudar es inmediato. El panel muestra las cuatro etapas con el último éxito de cada trabajo y lo guardado en 24 h (pronósticos, verificados, en cola).

## Ciclo del agente
El coordinador también vigila el **ciclo autónomo** (`CICLO_AUTONOMO.md`): avisa de un ciclo fallido (crítico), de un ciclo con problemas (aviso) y de más de 3 horas sin ciclos (aviso). El panel de modo automático muestra cómo salió el último.

## Limitación
Si toda la PC se apaga, el coordinador tampoco avisa (vive en la misma máquina). Para eso existe el **latido hacia fuera**: con `OPS_LATIDO_EXTERNO_URL` en el `.env`, el coordinador hace un `GET` a esa URL en cada ciclo (60 s). Se crea un monitor gratuito en un servicio externo (healthchecks.io, UptimeRobot o Better Stack: todos sirven), se le pone una tolerancia de unos 5 minutos y se pega su URL de «ping»; si los pings dejan de llegar, el servicio avisa por su cuenta. La URL es secreta: no se registra ni se devuelve. Vacía, está desactivado. Si se usa otra PC, cada una con su propio bot de Telegram y su propio monitor.

## Pruebas
`backend/tests/test_ops_coordinador.py` (43 con el informe semanal): reglas, eventos, horarios, acciones, permisos, ensayo de fallos y las señales con la base de las migraciones reales; web 84 y PWA 41.
