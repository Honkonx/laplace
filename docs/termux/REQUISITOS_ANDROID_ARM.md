# Requisitos para Termux Android ARM

## Alcance

Los scripts están pensados para **Termux en Android sobre ARM64/aarch64**. Se probaron en un dispositivo `arm64-v8a` (`uname -m` = `aarch64`) con un Termux que ya trae el repositorio glibc.

No se probaron en:

- Android x86/x86_64.
- ARMv7.
- Otras distribuciones Linux nativas.
- Windows (el proyecto tiene scripts `.bat`, pero estos scripts de Termux no).

El shebang está fijado a Termux:

```bash
#!/data/data/com.termux/files/usr/bin/bash
```

Por eso no son scripts portables a un Linux genérico.

## Requisitos comunes

- Android con Termux instalado desde una fuente actual (F-Droid o GitHub; evitar versiones antiguas de la Play Store).
- Bash de Termux.
- `pkg` disponible.
- Conexión a internet para descargar paquetes, Python, Debian/imagen y dependencias.
- Espacio libre suficiente.
- No se necesita root.
- El proyecto completo debe estar en el almacenamiento de Termux. La ruta recomendada es `$HOME/Laplace`; `instalar-termux.sh` la crea al clonar.
- `frontend/dist` y `pwa/dist` no vienen en el clon (están en `.gitignore`). La web y la PWA se compilan con `--con-web` (instala Node y pnpm). Sin ellas, API, bot y agente funcionan; el backend muestra una página que explica cómo agregarlas.
- `modelo/` debe existir para las comprobaciones del modelo histórico; el simulador Go/Rust es opcional.
- `.env` se crea o completa durante la instalación; no se necesitan secretos para arrancar, pero sí para pronósticos y bots reales.

### Automatización opcional

`termux/preparar-entorno.sh` detecta todo esto e instala lo que falte. No es obligatorio si el Termux ya lo trae todo, pero evita hacerlo a mano en uno limpio:

```bash
# Bootstrap desde cero en $HOME/Laplace
pkg install -y git
git clone https://github.com/Honkonx/laplace.git "$HOME/Laplace"
bash "$HOME/Laplace/instalar-termux.sh"

# Si el proyecto ya está copiado
./termux/preparar-entorno.sh detectar
./termux/preparar-entorno.sh instalar --modo auto --proyecto --configurar
```

Detalle completo: [preparar-entorno-termux.md](PREPARAR_ENTORNO.md).

### Comprobaciones útiles

```bash
uname -m
getprop ro.product.cpu.abi
pkg --version
df -h "$HOME"
```

Valores esperados:

```text
uname -m                 -> aarch64
ro.product.cpu.abi       -> arm64-v8a
pkg                      -> disponible
```

## Espacio en disco

Los tres runtimes no se usan a la vez, pero si se instalan los tres ocupan espacio. En las pruebas:

| Elemento | Tamaño aproximado |
| --- | ---: |
| `runtime-nativo` | 75 MB |
| `runtime-udocker` | 236 MB |
| `runtime-proot` | 236 MB |
| Contenedor udocker | 295 MB |
| Rootfs Debian de proot | 1.6 GB |
| `backend/db` | 650 MB |
| `frontend/dist` | 827 KB |

Reserva práctica: **3–6 GB libres** si vas a probar los tres modos o conservar sus runtimes. El instalador Linux exige al menos 2 GB libres antes de empezar.

## Requisitos por modo

### Nativo

Dependencias principales:

- `pkg`
- `bash`
- `python-glibc` (probado con 3.12.9)
- `libsqlite-glibc`
- Repositorio `termux-glibc` configurado
- `pip`/`venv` dentro del Python glibc
- Opcional: `nodejs` para `--con-web` y `--con-node`
- Dependencias de `backend/requirements.txt` desde PyPI

Lo instala automáticamente:

```bash
pkg install -y python-glibc libsqlite-glibc
```

pero **solo si el repositorio glibc está disponible**. `nativo.sh` no añade el repositorio; el script opcional `preparar-entorno.sh instalar --modo nativo --glibc` sí puede hacerlo.

Comprobación manual:

```bash
pkg show python-glibc
ls -l "$PREFIX/glibc/bin/python3.12"
cat "$PREFIX/etc/apt/sources.list.d/glibc.list"
```

Si el Termux ya trae el repositorio glibc, el archivo `glibc.list` existe; en un Termux estándar puede no existir.

### proot-distro

Dependencias del host:

- `pkg`
- `proot-distro`
- `proot` (lo instala como dependencia)
- `bash`

`termux/proot.sh` instala `proot-distro` automáticamente si falta:

```bash
pkg install -y proot-distro
```

Después descarga el distro Debian y, dentro, instala con `apt`:

```text
curl ca-certificates tar gzip coreutils findutils gawk
```

El instalador Linux descarga `uv` desde GitHub, Python 3.13 y las dependencias desde PyPI.

### udocker

Dependencias del host:

- `udocker` ya instalado (**`udocker.sh` no lo instala**)
- `python3` (`udocker.sh` instala `python` si falta)
- `proot` (`udocker.sh` lo instala si falta)
- `curl` (`udocker.sh` lo instala si falta)
- `tar` (`udocker.sh` lo instala si falta)
- `bash`

Comprobación:

```bash
command -v udocker
udocker version
```

Si no está, el paquete oficial de Termux es `udocker` (depende de `curl`, `proot`, `python` y `resolv-conf`):

```bash
pkg install -y udocker
```

`udocker.sh` instala `python`, `proot`, `curl` y `tar` si faltan, pero no `udocker`. El script opcional `preparar-entorno.sh` sí lo instala con `pkg install -y udocker`.

Dentro del contenedor se descarga la imagen `debian:bookworm-slim`, se instalan herramientas con `apt` y se ejecuta el instalador Linux, que usa `uv` y Python 3.13.

## Matriz: Termux limpio frente a uno que ya trae lo necesario

| Modo | ¿Funciona en Termux limpio estándar? | Qué falta o qué descarga |
| --- | --- | --- |
| Nativo | **No sin preparar el repo glibc** | Un Termux preparado ya trae `python-glibc`, `libsqlite-glibc` y `sources.list.d/glibc.list`. En uno limpio hay que añadir el repositorio glibc (`--glibc`). |
| proot | **Sí, con matices** | Necesita el proyecto y red. Instala `proot-distro`, descarga Debian, Python y dependencias. No necesita glibc en el host. |
| udocker | **No sin udocker** | Necesita `udocker` preinstalado; en un Termux limpio se instala con `pkg install -y udocker`. `preparar-entorno.sh` lo hace; `udocker.sh` no. |

En los tres casos:

- **No se descarga el código del proyecto.** Hay que copiarlo o clonarlo antes.
- **No se descargan secretos.** `.env` se genera con secretos propios y las claves de APIs se añaden después.
- Se descargan dependencias de Python y, en proot/udocker, el sistema base correspondiente.

## Añadir el repositorio glibc en Termux estándar

Si usas un Termux estándar y quieres el modo nativo, el repositorio es:

```bash
echo "deb https://packages-cf.termux.dev/apt/termux-glibc/ glibc stable" \
  > "$PREFIX/etc/apt/sources.list.d/glibc.list"
pkg update
```

Advertencia: es un repositorio de paquetes glibc para Termux. Añadirlo cambia el conjunto de paquetes disponibles; hazlo solo si sabes lo que implica. `nativo.sh` no lo añade automáticamente; `preparar-entorno.sh instalar --modo nativo --glibc` sí, y solo cuando se le pide explícitamente.

## Puertos y red

- `9001`: backend, API, bot de Telegram, planificador y web.
- `9004`: PWA estática.
- `9100`: agente de chat.
- `9200`: simulador opcional, solo si existen los binarios Go/Rust.

Por defecto escuchan en `127.0.0.1`. Con `--lan` se abren a la red local. No se debe encender más de un modo a la vez porque comparten puertos.

## Túnel Cloudflare

Está implementado en `termux/cloudflare.sh` y corre nativo en Termux para los tres modos:

```bash
./termux/cloudflare.sh preparar
./termux/cloudflare.sh configurar
./termux/cloudflare.sh iniciar
```

Los hostnames recomendados son `web` → `9001`, `pwa` → `9004` y `agente` → `9100`. Hay que agregar los orígenes públicos a `CORS_ORIGINS`; la guía completa está en [cloudflare-termux.md](CLOUDFLARE_TERMUX.md).

## Variables y secretos

- `.env` se crea desde `.env.example` y se completa con secretos propios.
- No se muestran tokens ni claves en la salida de los scripts.
- Las pruebas de Telegram muestran solo el nombre del bot (`getMe`), nunca el token.
- No copies `.env` a repositorios ni a documentación.
