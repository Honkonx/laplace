# Cloudflare Tunnel en Laplace + Termux

El conector corre **nativo en Termux**, fuera de proot y udocker, y sirve a los tres modos porque comparten `127.0.0.1`. El control está en [`termux/cloudflare.sh`](../../termux/cloudflare.sh); también se puede invocar como `./termux/nativo.sh cloudflare estado` (idéntico en `proot.sh` y `udocker.sh`). No se modifica código de la aplicación.

## Qué cambió frente a la investigación anterior

- `cloudflared` se ejecuta en Termux, no dentro del contenedor. En udocker el binario no existe dentro de la imagen; en proot se ve el de Termux, pero no hace falta usarlo ahí.
- Un solo conector atiende al backend de cualquiera de los tres modos. No se crean tres túneles ni se duplica el token.
- La PWA ya tiene su propio origen en `9004` y el agente en `9100`. La web/API siguen en `9001`.
- El código actualizado calcula el hostname del agente a partir del hostname de la web/PWA (`web.`/`pwa.` → `agente.`). Por eso conviene usar esos nombres.
- `laplace.py` conserva los orígenes públicos que ya estén en `CORS_ORIGINS` y añade los locales al arrancar. Los hostnames de Cloudflare deben estar en `.env`.

## Estado de las pruebas

En Termux se comprobó `cloudflared 2026.11.2`, con soporte de `--token-file`. `./termux/cloudflare.sh preparar` funciona y deja el binario listo. `estado` e `iniciar` fallan de forma controlada mientras no haya token:

```text
[FALLO] Falta CLOUDFLARE_TUNNEL_TOKEN_FILE en .env; ejecuta: ./termux/cloudflare.sh configurar
```

Todavía no se verificó con un túnel real (hace falta un token y un dominio propios). Para probarlo: configura el token con `./termux/cloudflare.sh configurar`, arranca los servicios y ejecuta `./termux/cloudflare.sh iniciar`. Ningún archivo del repositorio contiene tokens.

## Requisitos

- Termux ARM64 con `cloudflared` (`pkg install cloudflared`) y Python. `termux/cloudflare.sh preparar` instala ambos si faltan.
- Un túnel creado en **Cloudflare Zero Trust → Networks → Tunnels**, con su token.
- Tres hostnames públicos (o al menos el web) apuntando a los servicios locales:

| Hostname de ejemplo | Servicio local | Puerto |
| --- | --- | --- |
| `web.example.com` | backend, API, bot y web compilada | `http://127.0.0.1:9001` |
| `pwa.example.com` | PWA estática | `http://127.0.0.1:9004` |
| `agente.example.com` | agente de chat | `http://127.0.0.1:9100` |

Si usas otros nombres, recompila la web/PWA con `VITE_KAIROS_BACKEND_URL` y `VITE_LAPLACE_AGENT_URL`, o ajusta los hostnames para que sigan el patrón `web.`/`pwa.`/`agente.`.

## Configurar el token

El token es un secreto: no se pasa por la línea de comandos, no se imprime y no se guarda en el repositorio.

```bash
./termux/cloudflare.sh preparar
./termux/cloudflare.sh configurar
```

`configurar` pide la ruta de un archivo con el token o permite pegarlo sin eco. Si se pega, lo guarda en `~/.cloudflared/laplace-token` con permisos `600`, y escribe solo la **ruta** en `CLOUDFLARE_TUNNEL_TOKEN_FILE` dentro de `.env`.

También se puede indicar un archivo existente:

```bash
./termux/cloudflare.sh configurar --token-file "$HOME/.cloudflared/laplace-token"
```

Después, agrega los orígenes públicos a `CORS_ORIGINS` (la web y la PWA llaman al backend y al agente desde el navegador):

```bash
./termux/cloudflare.sh configurar \
  --origenes https://web.example.com,https://pwa.example.com
```

`configurar` sin `--origenes` pregunta por ellos si hay terminal. Los orígenes locales se conservan.

## Encender

Primero los servicios, en el modo elegido:

```bash
./termux/iniciar-todo.sh nativo
# o: ./termux/iniciar-todo.sh proot
# o: ./termux/iniciar-todo.sh udocker
# con el túnel en la misma orden: ./termux/iniciar-todo.sh nativo --cloudflare
```

En proot/udocker el arranque deja la terminal ocupada. Abre otra sesión de Termux para el túnel. El conector es el mismo en los tres casos:

```bash
./termux/cloudflare.sh iniciar
./termux/cloudflare.sh estado
./termux/cloudflare.sh logs
```

Para apagarlo:

```bash
./termux/cloudflare.sh detener
```

No hace falta `--lan`: el conector nativo llega a `127.0.0.1`. Tampoco hay que instalar `cloudflared` dentro de proot/udocker.

## Orden recomendado

1. Instalar y configurar las APIs de Laplace.
2. Compilar web y PWA si se quieren publicar (`./instalar-termux.sh --con-web` o `./termux/<modo>.sh instalar --con-web`).
3. Encender los servicios y comprobar `http://127.0.0.1:9001/` y `http://127.0.0.1:9004/`.
4. Configurar el token y los orígenes públicos.
5. Iniciar Cloudflare y comprobar que el túnel aparece **Healthy** en Zero Trust.
6. Abrir `https://web.example.com/` y probar login, PWA y agente.

## Seguridad

- El token del túnel es equivalente a una credencial de despliegue. Mantén el archivo en `600` y no lo copies a `.env`, argumentos ni registros.
- Para producción, valora **Cloudflare Access** delante de los hostnames, además del login de Laplace.
- No expongas el agente sin revisar sus permisos: tiene herramientas administrativas.
- No uses el túnel rápido `trycloudflare.com` para datos reales.
- Android puede suspender procesos en segundo plano. Si el túnel debe durar, usa `termux-wake-lock` mientras esté activo.
- El bot de Telegram usa polling; no necesita un hostname público.

## Problemas frecuentes

| Síntoma | Qué revisar |
| --- | --- |
| `No se encontró cloudflared en PATH` | `./termux/cloudflare.sh preparar` en Termux, no dentro de proot/udocker |
| `Falta CLOUDFLARE_TUNNEL_TOKEN_FILE` | Ejecutar `./termux/cloudflare.sh configurar` |
| El túnel está Healthy pero da 502 | El backend/PWA/agente de ese hostname no está encendido o el puerto no coincide |
| La web carga pero el agente falla | Falta el hostname `agente.` o el origen público no está en `CORS_ORIGINS` |
| Error de CORS | Agregar `https://web...` y `https://pwa...` con `--origenes` y reiniciar los servicios |
| Se cerró al iniciar | `./termux/cloudflare.sh logs` (el token nunca se muestra) |

## Archivos que usa

- `~/.cloudflared/laplace-token`: token local, permisos `600` (si se pegó desde el asistente).
- `.env`: `CLOUDFLARE_TUNNEL_TOKEN_FILE` y `CORS_ORIGINS`.
- `runtime/pids/cloudflared.pid`: PID del conector.
- `backend/logs/cloudflared.out.log` y `cloudflared.err.log`: registros.
