# Comparativa: nativo, udocker y proot

## Resumen

Los tres modos ejecutan el mismo backend y el mismo agente, usan los mismos puertos y comparten `.env` y la base de datos. Cambia el entorno donde corre Python:

| | Nativo | udocker | proot |
| --- | --- | --- | --- |
| Aislamiento | Ninguno; corre en Termux | Contenedor udocker | Debian con proot-distro |
| Python | 3.12.9 glibc de Termux | 3.13.18 dentro del contenedor | 3.13.18 dentro del Debian |
| Runtime | `runtime-nativo` | `runtime-udocker` | `runtime-proot` |
| Instalador interno | `pkg` + `pip` | `install/linux/instalar.sh` con `uv` | `install/linux/instalar.sh` con `uv` |
| Requisito especial | Repo `termux-glibc` | `udocker` preinstalado | `proot-distro` |
| Inicio | Vuelve al terminar | Queda en primer plano | Queda en primer plano |
| Velocidad | La más rápida | Intermedia | La más lenta |
| Disco aproximado | 75 MB de runtime | 236 MB + 295 MB de contenedor | 236 MB + 1.6 GB de rootfs |
| Uso recomendado | Uso diario con el repositorio glibc | Ya usar udocker/contenedores | Aislar el entorno Linux |

## Cómo se selecciona el modo

Cada script de entorno prepara su carpeta y actualiza el enlace `runtime`:

```text
runtime -> runtime-nativo
runtime -> runtime-udocker
runtime -> runtime-proot
```

Los comandos comunes usan ese enlace. `termux/despachar.sh` elige el modo según el argumento o, si no se indica, según el `runtime` actual. Para instalar sin modo explícito usa nativo.

Los tres modos comparten:

- `backend/db/bot_deportivo.db`
- `.env`
- `frontend/dist`
- `backend/logs/`
- `runtime/pids/`

Por eso no se pueden encender dos a la vez sin cambiar los puertos: todos intentan usar 9001 y 9100.

## Nativo

### Cómo funciona

Corre directamente en Termux. Usa `python-glibc` y `libsqlite-glibc` del repositorio `termux-glibc`. El venv se crea en `runtime-nativo/venv` y se parchea el ejecutable de Python para limpiar `LD_LIBRARY_PATH` antes de arrancar el intérprete real.

```bash
./termux/nativo.sh instalar --sin-asistente
./termux/configurar-todo.sh nativo
./termux/iniciar-todo.sh nativo --telegram
```

### Ventajas

- Menor consumo de disco.
- Arranque más rápido.
- No hay capa de contenedor.
- Es el modo natural en un Termux que ya trae el repositorio glibc y los paquetes necesarios.

### Limitaciones

- Depende de `python-glibc` y del repositorio glibc.
- En un Termux estándar sin ese repositorio, la instalación nativa falla.
- Menos aislamiento: comparte el entorno de Termux.
- Si se actualiza o rompe el Python glibc, hay que recrear el venv (`--rehacer`).

### Arranque y parada

`iniciar-todo` vuelve al terminar. Backend y agente quedan en segundo plano con sus PIDs.

```bash
./termux/nativo.sh estado
./termux/nativo.sh detener
```

## udocker

### Cómo funciona

udocker ejecuta un contenedor Debian sobre proot, sin root. El contenedor se llama `laplace` y usa `debian:bookworm-slim`. El proyecto se monta en `/opt/laplace` dentro del contenedor.

El script:

- Descarga la imagen si no existe.
- Crea el contenedor si no existe.
- Instala herramientas con `apt`.
- Ejecuta `install/linux/instalar.sh` dentro del contenedor.
- Guarda el runtime en `runtime-udocker`.

```bash
./termux/udocker.sh instalar --sin-asistente
./termux/configurar-todo.sh udocker
./termux/iniciar-todo.sh udocker --telegram
```

### Ventajas

- Entorno Debian completo y reproducible.
- No necesita el repositorio glibc del host.
- El contenedor queda creado para siguientes arranques.
- Útil si ya usas udocker o quieres separar dependencias del host.

### Limitaciones

- Requiere `udocker` preinstalado; el script no lo instala.
- Más espacio: imagen/contenedor + runtime + base de datos.
- Más lento que nativo.
- La sesión de arranque queda en primer plano con `tail -f /dev/null`.
- udocker usa proot por debajo, así que hereda algunas limitaciones de proot.

### Arranque y parada

`iniciar-todo` queda en primer plano. Para manejarlo:

```bash
# En otra terminal:
./termux/udocker.sh estado
./termux/udocker.sh detener
```

Al detener servicios, la sesión que quedó en `tail` puede seguir existiendo; en las pruebas se cerró también el proceso de sesión para dejar el equipo limpio.

## proot-distro

### Cómo funciona

Instala un Debian con `proot-distro` y ejecuta el instalador Linux dentro. El proyecto se comparte con `proot-distro login --bind "$RAIZ:$RAIZ"`, así que los datos son los mismos que en nativo/udocker.

```bash
./termux/proot.sh instalar --sin-asistente
./termux/configurar-todo.sh proot
./termux/iniciar-todo.sh proot --telegram
```

### Ventajas

- Es el modo más autónomo en un Termux limpio: instala `proot-distro` y descarga Debian.
- No necesita el repo glibc del host.
- Buen aislamiento sin root.
- Permite usar `apt` dentro del distro.

### Limitaciones

- Es el que más tarda en instalar y arrancar.
- El rootfs Debian ocupa aproximadamente 1.6 GB.
- La sesión de arranque queda en primer plano con `tail -f /dev/null`.
- El rendimiento es menor que nativo.
- Requiere conexión para descargar el distro y las dependencias.

### Arranque y parada

```bash
./termux/proot.sh estado
./termux/proot.sh detener
```

Para dejar el equipo limpio hay que cerrar también la sesión que mantiene `tail -f /dev/null`.

## Verificación en los tres modos

El comando común:

```bash
./termux/verificar.sh --telegram
```

comprueba:

- Python, dependencias y `.env`.
- Secretos propios, administrador, IA y fuentes de datos.
- Base de datos, integridad referencial y modelo histórico.
- Web en 9001 y PWA en 9004 (`index.html`, `manifest.json`, `sw.js`).
- Backend en 9001 y agente en 9100.
- Bots de Telegram con `getMe` si se pasa `--telegram`.

Sin `--config` ni `--servicios` revisa ambos. Con `--sin-agente` no exige el agente. Con `--sin-verificar` se omite la verificación automática del arranque.

## Resultados de las pruebas

| Modo | Instalación | Servicios | Telegram | Resultado |
| --- | --- | --- | --- | --- |
| Nativo | Correcta | Backend 9001 + agente 9100 | Ambos bots | 0 fallos / 0 avisos |
| udocker | Correcta | Backend 9001 + agente 9100 | Ambos bots | 0 fallos / 0 avisos |
| proot | Correcta | Backend 9001 + agente 9100 | Ambos bots | 0 fallos / 0 avisos |

Las pruebas se hicieron una detrás de otra: se apagaba el modo anterior antes de encender el siguiente. Al final se apagaron todos.

## Preparar el entorno

Un Termux que ya trae el repo glibc, `python-glibc`, `libsqlite-glibc`, `proot-distro` y `udocker` usa el flujo rápido directamente. Para un Termux limpio está el script separado:

```bash
./termux/preparar-entorno.sh detectar
./termux/preparar-entorno.sh instalar --modo auto --proyecto --configurar
```

`auto` elige nativo si glibc está listo; si no, proot. Para nativo en Termux estándar:

```bash
./termux/preparar-entorno.sh instalar --modo nativo --glibc --proyecto --configurar
```

El script no altera los demás scripts. Detalle en [preparar-entorno-termux.md](PREPARAR_ENTORNO.md).

## ¿Cuál elegir?

- **Nativo** si quieres el menor consumo y el Termux ya tiene el repo glibc.
- **proot** si vienes de un Termux limpio, quieres aislamiento y no te importa el espacio/tiempo.
- **udocker** si ya tienes udocker y prefieres un contenedor persistente.

Cloudflare Tunnel se controla con `./termux/cloudflare.sh` y corre nativo en Termux. El backend sigue en 9001, la PWA en 9004 y el agente en 9100; el modo elegido no cambia los puertos. Lo que se ajusta es la exposición, `CORS_ORIGINS` y la autenticación, no el runtime.
