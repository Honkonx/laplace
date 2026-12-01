# Laplace en Debian

Describe el código de hoy. Cada comando de esta guía se probó en Debian 13 (trixie) dentro de WSL con `systemd`; lo que no se pudo probar está marcado. Laplace no necesita permisos de administrador para instalarse: todo vive dentro de su carpeta. `sudo` solo hace falta para instalar las unidades del sistema.

## Qué corre y dónde
| Servicio | Módulo | Puerto | Qué hace |
|---|---|---|---|
| backend | `backend.api.main:app` | 9001 | la API, el bot de Telegram, el planificador y la web compilada |
| PWA | `backend.api.pwa_estatica:app` | 9004 | la SPA `pwa/dist`, si está compilada |
| agente | `backend.api.agent_main:app` | 9100 | el agente de chat |
| simulador (opcional) | binario Go `simd` | 9200 | el simulador de ligas; sin él se usa Python |

Todo escucha solo en `127.0.0.1`. Para abrirlo a internet hace falta un proxy inverso o un túnel (la VPS es la última fase del proyecto, `deploy-safety.md`): **no se expone 9001 ni 9100 directamente**.

## Requisitos
Debian o derivada con `glibc` (Debian 12 o 13, Ubuntu), `bash`, `curl` o `wget`, `tar`, `gzip` y `sha256sum`. Alpine (musl) no sirve: Node no publica binarios para musl. El instalador baja su propio Python (uv) y su propio Node con huellas SHA-256 verificadas; no toca el Python ni el Node del sistema.

## Instalación (sin sudo)
```
git clone <repositorio> laplace && cd laplace          # o descomprimir el paquete
./instalar.sh --sin-asistente --con-pruebas
./laplace.sh doctor
```
`--sin-asistente` no pregunta nada y crea el `.env` con secretos propios; luego `./configurar.sh` configura las claves (Telegram, fuentes de datos, IA). `--con-pruebas` instala pytest, pytest-xdist, ruff y hypothesis; sin él solo queda lo de producción.
Medido el 2026-11-18 en una instalación limpia: termina con código 0 y `laplace doctor` da 0 fallos y 7 avisos (los avisos son claves y tokens que aún no se configuraron). Repetir `./instalar.sh` (el paso de actualizar) tarda unos 2 segundos y termina igual: es repetible.

## Encender como servicio (`systemd`)
Las unidades están en `install/debian/`. El backend y el agente se encienden en primer plano y `systemd` los vigila (no se usa `laplace iniciar`, que deja los procesos en segundo plano).

**Para probar o en un equipo personal (unidades de usuario, sin sudo):**
```
./install/debian/instalar_servicios.sh --usuario
systemctl --user start laplace.target
systemctl --user status laplace-backend laplace-agente
journalctl --user -u laplace-backend -f
sudo loginctl enable-linger "$USER"      # que sigan activas sin sesión abierta (sin sudo da «Access denied»)
```
**Para un servidor (unidades del sistema, usuario propio `laplace`, endurecidas):**
```
sudo ./install/debian/instalar_servicios.sh --sistema
sudo systemctl start laplace.target
journalctl -u laplace-backend -f
```
Qué dejan las unidades del sistema: usuario `laplace` sin shell, `NoNewPrivileges`, `ProtectSystem=strict` (solo la carpeta de Laplace es escribible), `ProtectHome`, `PrivateTmp`, `Restart=on-failure` cada 5 s y registros en `journald`. `/etc/laplace/laplace.env` es opcional (por ejemplo `LAPLACE_PUERTO_BACKEND`); los secretos van en el `.env` de la carpeta, que queda en modo 600.
**Medido** (unidades de usuario en WSL): `systemd-analyze verify` sin errores; el backend responde `/health` a los 8 s de encender; si se mata el proceso con `kill -9`, la unidad vuelve a `active` a los 5 s y responde 6 s después; al detener no quedan procesos ni puertos ocupados. **No se probó** el modo `--sistema` contra el equipo (pide sudo); sí se verificaron sus unidades con `systemd-analyze verify`.

## Cloudflare Tunnel

El launcher host permite operar `cloudflared`, pero no instala el binario, crea las rutas remotas ni lo inicia junto con `laplace.target`. Instala `cloudflared` siguiendo la [guía oficial de Debian/Ubuntu](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/create-local-tunnel/) y configura un túnel remoto con hostnames separados para web/API, PWA y agente.

Guarda el token del túnel en un archivo local legible solo por la cuenta que ejecuta el conector. En `.env`, configura `CLOUDFLARE_TUNNEL_TOKEN_FILE` con la ruta a ese archivo; no pegues el token como valor. `--token-file` requiere `cloudflared` 2025.4.0 o posterior; el launcher comprueba que la ayuda instalada anuncie esa opción antes de iniciar ([parámetros oficiales](https://developers.cloudflare.com/tunnel/reference/run-parameters/)). Añade los orígenes HTTPS públicos de `web` y `pwa` a `CORS_ORIGINS` para que el backend y el agente permitan las llamadas de las interfaces.

Configura las rutas del túnel hacia `http://127.0.0.1:9001` (web/API), `http://127.0.0.1:9004` (PWA compilada) y `http://127.0.0.1:9100` (agente). Desde la raíz del repositorio, inicia y administra el conector con:

```sh
./laplace.sh tunnel iniciar
./laplace.sh tunnel estado
./laplace.sh tunnel logs
./laplace.sh tunnel detener
```

Si Laplace se ejecuta como servicio del sistema bajo la cuenta `laplace`, ejecuta también el launcher con esa cuenta y verifica que pueda leer el archivo del token y escribir en `runtime/pids/` y `backend/logs/`. El conector es independiente de `laplace.target`: se inicia manualmente y no vuelve a arrancar automáticamente tras reiniciar el host. No expongas los puertos de origen en la interfaz pública del servidor.

La matriz de ejecución Linux sigue pendiente en [`PLAN_PRUEBAS_CLOUDFLARE_MULTIPLATAFORMA.md`](PLAN_PRUEBAS_CLOUDFLARE_MULTIPLATAFORMA.md).

## Actualizar
```
systemctl --user stop laplace.target          # o sudo systemctl stop laplace.target
git pull
./instalar.sh --sin-asistente                 # repetible: completa lo que falte y aplica las migraciones
systemctl --user start laplace.target
```
Antes de actualizar una base con datos reales conviene un respaldo (siguiente sección). Las migraciones se aplican solas al arrancar si la base es SQLite local.

## Respaldo y restauración (SQLite)
```
python backend/scripts/backup_laplace.py                              # respalda la base de DATABASE_URL en backups/laplace/
python backend/scripts/backup_laplace.py --verificar backups/laplace/laplace_AAAAMMDD-HHMMSS.db.gz --contra backend/db/bot_deportivo.db
```
Usa la API de respaldo en línea de SQLite (consistente aunque la base esté en uso), comprime, guarda la huella SHA-256 y conserva los 14 más recientes. **Un respaldo no probado no cuenta:** `--verificar` lo restaura en un archivo temporal, comprueba la integridad y, con `--contra`, compara las filas de cada tabla. Para restaurar de verdad: detener los servicios, descomprimir el `.db.gz` sobre `backend/db/bot_deportivo.db` y encender.
Diario y automático: `./install/debian/instalar_servicios.sh --usuario --con-respaldo` (o `--sistema --con-respaldo`) habilita `laplace-backup.timer` (03:30, y al encender si el equipo estaba apagado). Por defecto queda instalado pero **apagado**.
Medido sobre una copia de 339 MB con datos: 108 MB comprimida, restaurada con integridad `ok`, 69 tablas y 1.258.033 filas, 0 diferencias. Para PostgreSQL: `infra/scripts/backup-postgres.sh`.

## Registros y vigilancia
- Con `systemd`: `journalctl -u laplace-backend -f` (o `--user`). `./laplace.sh logs backend` los muestra también.
- `./laplace.sh estado` dice qué responde; reconoce los servicios que inició `systemd`.
- `GET /health` (backend) devuelve el estado del servicio, de la cola de verificación y del esquema; `GET /health` (agente) y `/api/v1/health` son constantes. En la web, **Automático** (administradores) muestra el modo automático, el último ciclo del agente, las cuotas y los avisos.
- Un monitor externo (por ejemplo Healthchecks) recibe un latido: poner su URL en `OPS_LATIDO_EXTERNO_URL`; si el latido deja de llegar, el monitor avisa aunque el equipo entero esté caído.

## Seguridad
Usuario sin privilegios, solo `127.0.0.1`, secretos en `.env` (modo 600, fuera del repositorio), `x-kairos-key` solo para la app archivada, límite de peticiones en toda ruta pública (`docs/backend/SUPERFICIE_PUBLICA.md`). Un token de Telegram lo usa **una sola** instancia; dos instancias con el mismo token chocan.

## Windows siempre encendido
Ver `WINDOWS_SIEMPRE_ENCENDIDO.md`.
