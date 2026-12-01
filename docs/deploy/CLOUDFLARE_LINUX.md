# Publicar Laplace por Cloudflare Tunnel en Linux

Sirve para abrir la web, la PWA y el agente desde Internet con tu propio dominio. **No hace falta para usar Laplace**: en tu equipo funcionan en `localhost` sin tocar nada. Vale para Debian, Ubuntu, Fedora, Arch, macOS y WSL.

**Estado:** el control `laplace tunnel` está probado con el `cloudflared` real (su ayuda anuncia `--token-file`; arranca, se detiene y reconoce su proceso) y con procesos simulados. La conexión real con un dominio de punta a punta todavía no se ha probado; si algo no coincide con esta guía, abre un issue.

## Qué obtienes
| Dirección pública | Servicio local |
|---|---|
| `https://web.<dominio>` | web y API, `http://localhost:9001` |
| `https://pwa.<dominio>` | PWA, `http://localhost:9004` |
| `https://agente.<dominio>` | agente de chat, `http://localhost:9100` |

Los prefijos `web.`, `pwa.` y `agente.` importan: la web y la PWA calculan la dirección del agente reemplazando el prefijo.

## Qué necesitas
- Laplace instalado con la web y la PWA: `./instalar.sh --con-web` (y funcionando en `localhost`).
- Una cuenta de Cloudflare con un dominio que ella administre.
- `cloudflared` 2025.4.0 o más nuevo (la versión debe aceptar `--token-file`).
- En WSL, Laplace y `cloudflared` van **dentro de WSL**, en el disco de Linux (`~/laplace`).

## Pasos
Abre una terminal en la carpeta de Laplace (`cd ~/laplace`).

**1. Instalar `cloudflared`**
Cloudflare publica paquetes para Debian y Ubuntu (repositorio `apt`), Fedora y derivadas (`yum`/`dnf`), Arch y un binario suelto: sigue la [página oficial de descargas](https://developers.cloudflare.com/tunnel/downloads/) para tu distribución. Después comprueba:
```
cloudflared --version
cloudflared tunnel run --help | grep -- --token-file
```
La segunda orden debe mostrar una línea con `--token-file`.

**2. Crear el túnel en Cloudflare**
En el panel de Cloudflare (Zero Trust, sección de túneles; el nombre del menú puede cambiar) crea un túnel de tipo *Cloudflared*, ponle un nombre y **copia su token**. Guía oficial: [crear un túnel](https://developers.cloudflare.com/tunnel/get-started/).

**3. Guardar el token en un archivo (no en la línea de comandos)**
```
mkdir -p .secrets
${EDITOR:-nano} .secrets/cloudflare-tunnel-token
chmod 600 .secrets/cloudflare-tunnel-token
```
Pega el token, guarda y cierra. La carpeta `.secrets` no se sube a git. Un secreto en un argumento queda en el historial y en la lista de procesos: por eso Laplace solo recibe la **ruta** del archivo.

**4. Decirle a Laplace dónde está el token y qué orígenes aceptar**
Edita `.env` y agrega o completa:
```
CLOUDFLARE_TUNNEL_TOKEN_FILE=.secrets/cloudflare-tunnel-token
CORS_ORIGINS=<lo que ya tenga>,https://web.<dominio>,https://pwa.<dominio>
```

**5. Publicar los tres servicios en el túnel**
En el túnel de Cloudflare agrega tres *public hostnames* (rutas públicas), todos con tipo `HTTP`:

| Subdominio | Dominio | URL del servicio |
|---|---|---|
| `web` | `<dominio>` | `localhost:9001` |
| `pwa` | `<dominio>` | `localhost:9004` |
| `agente` | `<dominio>` | `localhost:9100` |

**6. Encender**
```
./laplace.sh iniciar
./laplace.sh tunnel iniciar
./laplace.sh tunnel estado
```
En el panel de Cloudflare el túnel debe aparecer como **Healthy**. Abre `https://web.<dominio>` y `https://pwa.<dominio>`.

**7. Apagar**
```
./laplace.sh tunnel detener
```

## Si algo falla
| Síntoma | Qué hacer |
|---|---|
| `cloudflared se cerró al iniciar` | `./laplace.sh tunnel logs`; casi siempre el token está mal copiado |
| `La versión de cloudflared no anuncia soporte para --token-file` | actualizar `cloudflared` |
| `Configura CLOUDFLARE_TUNNEL_TOKEN_FILE en .env` | falta el paso 3 o 4, o el archivo está vacío |
| La web abre pero el agente no responde | el subdominio no empieza por `web.` o `pwa.`, o falta `agente.`; o fija `VITE_LAPLACE_AGENT_URL` al compilar la web |
| El navegador dice error de CORS | falta el origen en `CORS_ORIGINS` (paso 4); reinicia con `laplace detener` e `iniciar` |
| Cloudflare responde 502 | Laplace no está encendido (`./laplace.sh estado`) |

## Seguridad
- Todo lo publicado queda accesible desde Internet: la protección es el inicio de sesión de Laplace. `/docs` y `/openapi.json` van cerrados por defecto.
- Un token sirve a **un** conector. No lo reutilices en otro túnel ni en otro proyecto, y no lo pegues en chats ni capturas.
- Para limitar quién entra, Cloudflare Access puede ir delante de un hostname de pruebas o de administración.
- El túnel no arranca solo con el equipo: las unidades `systemd` de [`DEBIAN.md`](DEBIAN.md) cubren el backend, la PWA y el agente, pero todavía no el conector.
