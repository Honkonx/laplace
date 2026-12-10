# Laplace en Termux (Android ARM64)

Describe los scripts de `termux/` y los de la raíz (`instalar-termux.sh`, `configurar-termux.sh`, `iniciar-termux.sh`), que instalan y controlan Laplace en Termux. El código de la aplicación (`backend/`, `frontend/`, `install/`, etc.) no se modifica desde estos scripts: los instaladores se limitan a invocar sus comandos existentes.

## Empezar

```bash
pkg install -y git && git clone https://github.com/Honkonx/laplace.git "$HOME/Laplace" && bash "$HOME/Laplace/instalar-termux.sh"
cd "$HOME/Laplace"
./configurar-termux.sh   # claves, administrador y verificación
./iniciar-termux.sh      # enciende el backend y el agente
```

## Índice

- [Requisitos para Termux Android ARM](REQUISITOS_ANDROID_ARM.md)
- [Comparativa nativo, udocker y proot](COMPARATIVA_MODOS.md)
- [Preparar el entorno de Termux](PREPARAR_ENTORNO.md)
- [Cloudflare Tunnel en Termux](CLOUDFLARE_TERMUX.md)
- [Operar de forma continua (semanas o un mes)](OPERACION_24_7.md)

## Estado de las pruebas

Los tres modos se probaron de forma secuencial, deteniendo el anterior antes de encender el siguiente para no ocupar los mismos puertos:

| Modo | Instalación | Arranque + verificación | Resultado |
| --- | --- | --- | --- |
| Nativo | `./termux/nativo.sh instalar --sin-asistente` | `./termux/iniciar-todo.sh nativo --telegram` | 0 fallos / 0 avisos |
| udocker | `./termux/udocker.sh instalar --sin-asistente` | `./termux/iniciar-todo.sh udocker --telegram` | 0 fallos / 0 avisos |
| proot | `./termux/proot.sh instalar --sin-asistente` | `./termux/iniciar-todo.sh proot --telegram` | 0 fallos / 0 avisos |

> Última revisión (2026-11-30): se repitieron las instalaciones de udocker y proot. Los scripts completaron rutas, dependencias, entornos y migraciones, pero `doctor.py` detectó corrupción SQLite en `backend/db/bot_deportivo.db`. No es un fallo de los scripts: hay que restaurar un backup o reparar la base antes de arrancar servicios. No se incluye la base de datos en el paquete para PC.

Al terminar las pruebas los servicios quedaron apagados. El enlace `runtime` apunta actualmente a `runtime-proot`, pero no hay backend ni agente corriendo.

## Inicio rápido

Desde la raíz del proyecto:

### Termux limpio o entorno nuevo

Laplace se instala en `$HOME/Laplace` con el bootstrap del repositorio:

```bash
pkg install -y git
git clone https://github.com/Honkonx/laplace.git "$HOME/Laplace"
bash "$HOME/Laplace/instalar-termux.sh"
```

Si ya tienes los scripts en una copia del proyecto:

```bash
./termux/preparar-entorno.sh detectar
./termux/preparar-entorno.sh instalar --modo auto --proyecto --configurar
```

Para compilar web y PWA en la misma pasada: agrega `--con-web` a `instalar-termux.sh`.

`auto` elige nativo si ya hay glibc; si no, elige proot. En un Termux estándar sin repositorio glibc, `--glibc` hace que `auto` elija nativo; también puedes forzarlo:

```bash
./termux/preparar-entorno.sh instalar --modo nativo --glibc --proyecto --configurar
```

### Nativo

```bash
./termux/nativo.sh instalar --sin-asistente
./termux/configurar-todo.sh nativo
./termux/iniciar-todo.sh nativo --telegram
```

### udocker

```bash
# Opción rápida si falta udocker: pkg install -y udocker
# o usa preparar-entorno.sh, que lo instala.
./termux/udocker.sh instalar --sin-asistente
./termux/configurar-todo.sh udocker
./termux/iniciar-todo.sh udocker --telegram
```

### proot-distro

```bash
./termux/proot.sh instalar --sin-asistente
./termux/configurar-todo.sh proot
./termux/iniciar-todo.sh proot --telegram
```

### Control común

```bash
./termux/estado.sh          # usa el runtime actual
./termux/verificar.sh       # configuración + servicios
./termux/detener.sh         # apaga backend y agente del runtime actual
./termux/<modo>.sh estado
./termux/<modo>.sh detener
```

En nativo `iniciar` vuelve al terminar de arrancar. En proot y udocker la orden queda en primer plano con `tail -f /dev/null`; hay que mantener esa terminal abierta y usar otra para `detener`, o cerrar la sesión con Ctrl+C.

## ¿Funciona en un Termux limpio?

`instalar-termux.sh` sí es un bootstrap: si se ejecuta suelto, clona el repositorio en `$HOME/Laplace`; si ya está dentro del proyecto, usa esa copia. `preparar-entorno.sh` prepara las dependencias del sistema. Ninguno descarga `frontend/dist` ya compilada ni rellena secretos reales: la web/PWA se compilan con `--con-web`, y las claves se ponen con `configurar`.

Resumen por modo:

- **Nativo:** necesita el repositorio `termux-glibc` con `python-glibc`, `libsqlite-glibc` y el archivo `sources.list.d/glibc.list`. Si el Termux no lo trae, `instalar-termux.sh --glibc` lo añade; sin él, `pkg install python-glibc libsqlite-glibc` falla y el script no lo añade por su cuenta.
- **proot:** es el modo más autónomo. Instala `proot-distro` con `pkg` si falta, descarga Debian, instala las herramientas con `apt`, descarga Python con `uv` e instala las dependencias con `pip`. No necesita el repositorio glibc, pero sí el proyecto y conexión a internet.
- **udocker:** requiere que `udocker` ya esté instalado. El script propio de udocker no lo instala, pero `termux/preparar-entorno.sh` sí lo instala con `pkg install udocker`.

En los tres casos se descargan dependencias, pero **no el código del proyecto**. Los detalles y la matriz completa están en [requisitos](REQUISITOS_ANDROID_ARM.md). El script opcional [preparar-entorno](PREPARAR_ENTORNO.md) automatiza la detección y la instalación de estas dependencias.

## Puertos y datos

- Backend, API, bot de Telegram, planificador y web: `127.0.0.1:9001`.
- PWA estática: `127.0.0.1:9004`.
- Agente de chat: `127.0.0.1:9100`.
- Simulador opcional: `127.0.0.1:9200`.
- Web: `http://127.0.0.1:9001/` · PWA: `http://127.0.0.1:9004/`.
- Logs: `backend/logs/`.
- PIDs: `runtime/pids/`.
- Base de datos y `.env`: se comparten entre los tres modos; los cambios de datos y claves persisten al cambiar de runtime.

Por defecto todo escucha solo en localhost. `--lan` abre los puertos a la red local. Cloudflare se controla con `./termux/cloudflare.sh` y corre nativo en Termux para los tres modos. La guía completa, con los hostnames `web`/`pwa`/`agente` y CORS, está en [cloudflare-termux.md](CLOUDFLARE_TERMUX.md).

## Seguridad

- No se imprimen ni se copian tokens, claves API ni contraseñas.
- `.env` contiene secretos reales y no debe subirse al repositorio.
- Los scripts no piden root ni usan `sudo`.
- `--lan` expone la web y los servicios a la red local; no lo uses en redes no confiables sin autenticación adicional.
