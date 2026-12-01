# Preparar el entorno de Termux

`termux/preparar-entorno.sh` detecta y prepara las dependencias de Termux que necesita Laplace. Para un Termux limpio, el bootstrap `instalar-termux.sh` clona el proyecto en `$HOME/Laplace` y llama a este script. Ninguno modifica `backend/`, `frontend/`, `install/` ni los demás scripts de `termux/`.


## Qué hace

- Detecta si está corriendo en Termux y en ARM64/aarch64.
- Comprueba el proyecto: `backend/requirements.txt`, `frontend/dist`, `modelo/`.
- Comprueba el repositorio `termux-glibc`, `python-glibc` y `libsqlite-glibc`.
- Comprueba `proot-distro`, `proot`, `udocker`, `curl`, `tar` y `gzip`.
- Comprueba espacio libre.
- Recomienda un modo: nativo si glibc está listo; si no, proot; udocker solo si ya existe. Con `--glibc`, `auto` elige nativo aunque falte el repositorio.
- Instala lo que falte, de forma idempotente.
- Opcionalmente llama al instalador del proyecto (`termux/<modo>.sh instalar --sin-asistente`) y a `configurar-todo`.

`preparar-entorno.sh` no descarga el código: supone que ya está copiado. El bootstrap `instalar-termux.sh` sí clona el repositorio si se ejecuta suelto. Ninguno arranca backend ni agente.

## Uso

### Solo detectar

No cambia nada. Es lo primero que conviene ejecutar:

```bash
./termux/preparar-entorno.sh
# o
./termux/preparar-entorno.sh detectar
```

Salida esperada en un Termux con los tres modos disponibles:

```text
==> Entorno detectado
    Termux:                  sí
    Arquitectura:            aarch64
    Proyecto:                sí
    Espacio libre:           80296 MB
    Repo termux-glibc:       sí
    python-glibc:            .../usr/glibc/bin/python3.12
    libsqlite-glibc:         sí
    proot-distro:            sí
    udocker:                 sí
    proot:                   sí
    curl/tar/gzip:           sí
    frontend/dist:           sí
    pwa/dist:                sí
    cloudflared:             sí
    modelo/:                 sí
    runtime:                 runtime-proot
    Modo recomendado:        nativo
    [OK] entorno completo: nativo, proot y udocker disponibles
```

### Preparar un Termux limpio para proot

En un Termux sin glibc ni udocker, `auto` elige proot. Este comando instala herramientas base, `proot-distro`, el proyecto dentro de proot (descarga Debian y Python) y abre la configuración:

```bash
./termux/preparar-entorno.sh instalar --modo auto --proyecto --configurar
```

Si no quieres configuración interactiva:

```bash
./termux/preparar-entorno.sh instalar --modo auto --proyecto
./termux/iniciar-todo.sh proot --telegram
```

### Preparar nativo en un Termux limpio

Nativo necesita el repositorio `termux-glibc`. Si el Termux no lo trae hay que pedirlo explícitamente:

```bash
./termux/preparar-entorno.sh instalar --modo nativo --glibc --proyecto --configurar
```

`--glibc` añade `sources.list.d/glibc.list`, ejecuta `pkg update` e instala `python-glibc` y `libsqlite-glibc`. Es un repositorio de terceros; no se añade sin ese flag.

### Preparar udocker

`udocker` está en el repositorio principal de Termux. El script lo instala con `pkg`:

```bash
./termux/preparar-entorno.sh instalar --modo udocker --proyecto --configurar
```

Si quieres udocker además del modo elegido:

```bash
./termux/preparar-entorno.sh instalar --modo proot --con-udocker
```

### Preparar los tres modos

```bash
./termux/preparar-entorno.sh instalar --modo todos --glibc
```

Sin `--glibc`, omite nativo y prepara proot + udocker.

### Ver las órdenes sin ejecutarlas

```bash
./termux/preparar-entorno.sh instalar --modo auto --proyecto --configurar --dry-run
```

### Actualizar índices antes de instalar

```bash
./termux/preparar-entorno.sh instalar --modo auto --actualizar
```

## Qué instala exactamente

| Grupo | Paquetes/acciones |
| --- | --- |
| Base | `curl tar gzip coreutils findutils gawk python`; `cloudflared` si el paquete está disponible |
| Nativo | repositorio `termux-glibc` (solo con `--glibc`), `python-glibc`, `libsqlite-glibc` |
| proot | `proot-distro` |
| udocker | `udocker` (depende de `curl`, `proot`, `python` y `resolv-conf`) |

El instalador del proyecto, si se usa `--proyecto`, hace el resto:

- Nativo: crea `runtime-nativo/venv`, instala `backend/requirements.txt` con pip, prepara `.env` y migra la base de datos.
- proot: descarga Debian, instala herramientas con `apt`, descarga Python 3.13 con `uv` e instala dependencias.
- udocker: descarga/crea el contenedor `laplace` con `debian:bookworm-slim` y ejecuta el instalador Linux dentro.

## Un Termux con los tres modos

Un Termux completo ya trae:

- `sources.list.d/glibc.list` con `termux-glibc`.
- `python-glibc` 3.12.9.
- `libsqlite-glibc` 3.53.4.
- `udocker` 1.3.17-5 desde el repositorio principal de Termux.
- `proot-distro` 5.10.3.
- `proot`, `curl`, `tar`, `gzip`, `coreutils`, `findutils`, `gawk`.

Por eso el detector lo clasifica como **«entorno completo»**: no se detecta una marca, se detectan capacidades. Si otro Termux tiene los mismos paquetes, también funciona.

## Termux limpio: qué falta

| Modo | ¿Listo en Termux limpio? | Qué hace el script |
| --- | --- | --- |
| Nativo | No | Con `--glibc` añade el repo y instala Python glibc + SQLite glibc. Sin `--glibc` falla con instrucciones. |
| proot | Sí, con red y proyecto | Instala `proot-distro`; el proyecto descarga Debian y Python. |
| udocker | No | Instala `udocker` desde `pkg`; el proyecto descarga la imagen y las dependencias. |

En todos los casos hace falta:

- El proyecto ya copiado.
- Conexión a internet.
- Espacio libre (2 GB mínimo; 3–6 GB si se conservan varios modos).
- No se necesitan secretos para preparar el entorno.

## Seguridad y límites

- No se ejecuta como root.
- No imprime tokens ni claves.
- `--glibc` modifica la configuración de repositorios de Termux; es explícito y opcional.
- `--dry-run` no instala ni modifica nada.
- No inicia servicios; después hay que usar `iniciar-todo`.
- No hay dos modos a la vez: los tres usan 9001 (web/API), 9004 (PWA) y 9100 (agente).
- No clona el proyecto ni compila la web/PWA: el clon lo hace `instalar-termux.sh` y la compilación se pide con `--con-web`.
- `cloudflared` es opcional y se instala si el paquete está disponible; el túnel se controla aparte con `cloudflare.sh`.
- `pkg` puede pedir elegir un mirror la primera vez; es normal en Termux.

## Pruebas realizadas

En un Termux completo:

```bash
./termux/preparar-entorno.sh detectar
./termux/preparar-entorno.sh instalar --modo auto --dry-run
./termux/preparar-entorno.sh instalar --modo auto
```

Resultado:

- Detección: nativo, proot y udocker disponibles; recomendación nativo.
- Dry-run de nativo, proot, udocker y todos: correcto.
- Instalación real en modo auto: `pkg install` idempotente; nativo preparado; 0 errores.
- No se modificaron los demás scripts ni el código del proyecto.

## Siguiente paso

Después de preparar el entorno:

```bash
./termux/configurar-todo.sh <modo>
./termux/iniciar-todo.sh <modo> --telegram
./termux/cloudflare.sh configurar   # opcional, para publicar
```

O directamente:

```bash
./termux/preparar-entorno.sh instalar --modo auto --proyecto --configurar
```
