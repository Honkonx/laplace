#!/data/data/com.termux/files/usr/bin/bash
# cloudflare.sh — controla el conector Cloudflare de Laplace desde Termux.
#
# Uso:
#   ./termux/cloudflare.sh preparar
#   ./termux/cloudflare.sh configurar [--token-file RUTA] [--origenes URL1,URL2]
#   ./termux/cloudflare.sh iniciar|estado|detener|logs
#
# El conector corre en Termux nativo, fuera de proot/udocker: un solo proceso
# sirve al backend de cualquiera de los tres modos (comparten 127.0.0.1).
#
set -euo pipefail

SCRIPT_USO="${BASH_SOURCE[0]}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=comun.sh
source "$DIR/comun.sh"

ACCION="estado"
if [ $# -gt 0 ]; then
  ACCION="$1"
  shift
fi
TOKEN_FILE=""
ORIGENES=""

while [ $# -gt 0 ]; do
  case "$1" in
    --token-file)
      [ $# -ge 2 ] || fallo "Falta el valor de --token-file."
      TOKEN_FILE="$2"; shift ;;
    --token-file=*) TOKEN_FILE="${1#*=}" ;;
    --origenes)
      [ $# -ge 2 ] || fallo "Falta el valor de --origenes."
      ORIGENES="$2"; shift ;;
    --origenes=*) ORIGENES="${1#*=}" ;;
    -h|--help) uso "$SCRIPT_USO"; exit 0 ;;
    --) shift; break ;;
    -*) fallo "Opción desconocida: $1 (usa --help)" ;;
    *) fallo "Argumento desconocido: $1 (usa --help)" ;;
  esac
  shift
done
[ $# -eq 0 ] || fallo "Argumento desconocido: $1 (usa --help)"

case "$ACCION" in
  preparar|instalar|configurar|iniciar|estado|detener|logs) ;;
  -h|--help) uso "$SCRIPT_USO"; exit 0 ;;
  *) fallo "Acción desconocida: $ACCION (usa preparar, configurar, iniciar, estado, detener o logs)." ;;
esac

leer_env() {
  python3 - "$RAIZ/.env" "$1" <<'PY'
import pathlib, sys
ruta, clave = pathlib.Path(sys.argv[1]), sys.argv[2]
if not ruta.is_file():
    raise SystemExit(1)
for linea in ruta.read_text(encoding="utf-8").splitlines():
    if linea.startswith(clave + "="):
        print(linea.split("=", 1)[1].strip().strip('"').strip("'"))
        raise SystemExit(0)
raise SystemExit(1)
PY
}

fijar_env() {
  python3 - "$RAIZ/.env" "$1" "$2" <<'PY'
import pathlib, sys
ruta, clave, valor = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
if not ruta.is_file():
    raise SystemExit("Falta .env: ejecuta primero el instalador de Laplace.")
lineas = ruta.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
for i, linea in enumerate(lineas):
    if linea.startswith(clave + "="):
        lineas[i] = f"{clave}={valor}"
        break
else:
    while lineas and lineas[-1] == "":
        lineas.pop()
    lineas.append(f"{clave}={valor}")
ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
PY
}

agregar_cors() {
  python3 - "$RAIZ/.env" "$1" <<'PY'
import pathlib, sys
ruta, nuevos = pathlib.Path(sys.argv[1]), [u.strip() for u in sys.argv[2].split(",") if u.strip()]
if not ruta.is_file():
    raise SystemExit("Falta .env: ejecuta primero el instalador de Laplace.")
lineas = ruta.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
actuales = ""
for linea in lineas:
    if linea.startswith("CORS_ORIGINS="):
        actuales = linea.split("=", 1)[1].strip().strip('"').strip("'")
        break
lista = [o.strip() for o in actuales.split(",") if o.strip()]
for url in nuevos:
    if url not in lista:
        lista.append(url)
valor = ",".join(lista)
for i, linea in enumerate(lineas):
    if linea.startswith("CORS_ORIGINS="):
        lineas[i] = f"CORS_ORIGINS={valor}"
        break
else:
    while lineas and lineas[-1] == "":
        lineas.pop()
    lineas.append(f"CORS_ORIGINS={valor}")
ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
PY
}

ruta_token_configurada() {
  local valor
  valor="$(leer_env CLOUDFLARE_TUNNEL_TOKEN_FILE 2>/dev/null || true)"
  [ -n "$valor" ] || return 1
  case "$valor" in
    "~") valor="$HOME" ;;
    "~/"*) valor="$HOME/${valor#~/}" ;;
    /*) ;;
    *) valor="$RAIZ/$valor" ;;
  esac
  printf '%s\n' "$valor"
}

asegurar_herramientas() {
  command -v pkg >/dev/null 2>&1 || fallo "No encuentro pkg. Este script es para Termux."
  if ! command -v cloudflared >/dev/null 2>&1; then
    paso "Instalando cloudflared"
    pkg install -y cloudflared || fallo "No se pudo instalar cloudflared."
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    paso "Instalando Python para el control del túnel"
    pkg install -y python || fallo "No se pudo instalar Python."
  fi
  ok "cloudflared: $(cloudflared --version 2>&1 | head -n 1)"
}

comprobar_token() {
  local ruta
  ruta="$(ruta_token_configurada || true)"
  [ -n "$ruta" ] || fallo "Falta CLOUDFLARE_TUNNEL_TOKEN_FILE en .env; ejecuta: ./termux/cloudflare.sh configurar"
  [ -f "$ruta" ] && [ -s "$ruta" ] || fallo "El archivo de token configurado no existe o está vacío: $ruta"
}

regenerar_laplace() {
  local accion="$1"
  comprobar_token
  if [ "$accion" = iniciar ]; then
    command -v cloudflared >/dev/null 2>&1 || fallo "No se encontró cloudflared; ejecuta: ./termux/cloudflare.sh preparar"
  fi
  ( cd "$RAIZ" && env -u LD_LIBRARY_PATH python3 install/comun/laplace.py tunnel "$accion" )
}

case "$ACCION" in
  preparar|instalar)
    asegurar_herramientas
    if ruta="$(ruta_token_configurada 2>/dev/null)"; then
      if [ -f "$ruta" ] && [ -s "$ruta" ]; then
        ok "token configurado en $ruta"
      else
        aviso "el token configurado no existe o está vacío: $ruta"
      fi
    else
      aviso "sin token configurado; cuando lo tengas ejecuta: ./termux/cloudflare.sh configurar"
    fi
    ;;
  configurar)
    asegurar_herramientas
    [ -f "$RAIZ/.env" ] || fallo "Falta .env: ejecuta primero ./instalar-termux.sh o el instalador de Laplace."
    if [ -z "$TOKEN_FILE" ]; then
      printf 'Ruta de un archivo con el token [vacío = pegar el token ahora]: '
      IFS= read -r TOKEN_FILE || true
    fi
    if [ -z "$TOKEN_FILE" ]; then
      TOKEN=""
      printf 'Token del túnel (no se mostrará): '
      IFS= read -rs TOKEN || true
      printf '\n'
      [ -n "$TOKEN" ] || fallo "No se recibió ningún token."
      mkdir -p "$HOME/.cloudflared"
      umask 077
      printf '%s' "$TOKEN" > "$HOME/.cloudflared/laplace-token"
      chmod 600 "$HOME/.cloudflared/laplace-token"
      unset TOKEN
      TOKEN_FILE="$HOME/.cloudflared/laplace-token"
    fi
    case "$TOKEN_FILE" in
      "~") TOKEN_FILE="$HOME" ;;
      "~/"*) TOKEN_FILE="$HOME/${TOKEN_FILE#~/}" ;;
    esac
    [ -f "$TOKEN_FILE" ] && [ -s "$TOKEN_FILE" ] || fallo "El archivo de token no existe o está vacío: $TOKEN_FILE"
    TOKEN_FILE="$(cd "$(dirname "$TOKEN_FILE")" && pwd)/$(basename "$TOKEN_FILE")"
    fijar_env CLOUDFLARE_TUNNEL_TOKEN_FILE "$TOKEN_FILE" || fallo "No se pudo guardar la ruta del token en .env."
    ok "CLOUDFLARE_TUNNEL_TOKEN_FILE configurado (el token no se muestra)"
    if [ -z "$ORIGENES" ] && [ -t 0 ] && [ -t 1 ]; then
      printf 'Orígenes públicos para CORS (coma, vacío = omitir): '
      IFS= read -r ORIGENES || true
    fi
    if [ -n "$ORIGENES" ]; then
      agregar_cors "$ORIGENES" || fallo "No se pudieron agregar los orígenes a CORS_ORIGINS."
      ok "orígenes públicos agregados a CORS_ORIGINS"
    fi
    echo "  siguiente: ./termux/cloudflare.sh iniciar"
    ;;
  iniciar|detener)
    regenerar_laplace "$ACCION" ;;
  estado)
    if ruta="$(ruta_token_configurada 2>/dev/null)"; then
      [ -f "$ruta" ] && [ -s "$ruta" ] || fallo "El archivo de token configurado no existe o está vacío: $ruta"
      regenerar_laplace estado
    else
      echo "cloudflared: sin token configurado (./termux/cloudflare.sh configurar)"
      exit 1
    fi
    ;;
  logs)
    ( cd "$RAIZ" && env -u LD_LIBRARY_PATH python3 install/comun/laplace.py tunnel logs )
    ;;
esac
