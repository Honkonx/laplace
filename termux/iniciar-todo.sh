#!/data/data/com.termux/files/usr/bin/bash
# iniciar-todo.sh — migra, enciende backend/agente/web y verifica.
#
# Uso:
#   ./termux/iniciar-todo.sh [nativo|proot|udocker] [--lan] [--sin-agente]
#                            [--telegram] [--json] [--sin-verificar] [--cloudflare]
#
# La web/API va en 9001, la PWA en 9004 y el agente en 9100. En proot/udocker
# la terminal queda abierta; Ctrl+C cierra la sesión.
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=comun.sh
source "$DIR/comun.sh"

MODO=""
CLOUDFLARE=0
while [ $# -gt 0 ]; do
  case "$1" in
    nativo|native|termux) MODO="nativo" ;;
    proot|proot-distro|distro) MODO="proot" ;;
    udocker|docker|contenedor) MODO="udocker" ;;
    --lan) LAN=1 ;;
    --sin-agente) SIN_AGENTE=1 ;;
    --telegram) VERIFICAR_TELEGRAM=1 ;;
    --json) VERIFICAR_JSON=1 ;;
    --sin-verificar) SIN_VERIFICAR=1 ;;
    --cloudflare|--tunel|--tunnel) CLOUDFLARE=1 ;;
    --config) VERIFICAR_CONFIG=1 ;;
    --servicios) VERIFICAR_SERVICIOS=1 ;;
    -h|--help) uso "$0"; exit 0 ;;
    --) shift; break ;;
    -*) fallo "Opción desconocida: $1 (usa --help)" ;;
    *) fallo "Argumento desconocido: $1 (usa --help)" ;;
  esac
  shift
done
[ $# -eq 0 ] || fallo "Argumento desconocido: $1 (usa --help)"

if [ -z "$MODO" ]; then
  MODO="$(modo_desde_runtime)"
fi
case "$MODO" in
  nativo|proot|udocker) ;;
  *) fallo "Entorno desconocido: $MODO (usa nativo, proot o udocker)." ;;
esac

if [ "$SIN_VERIFICAR" = 0 ]; then
  VERIFICAR_CONFIG=1
fi
construir_flags
EXTRA_FLAGS=()
if [ "$SIN_VERIFICAR" = 1 ]; then
  EXTRA_FLAGS+=(--sin-verificar)
fi
preparar_runtime "$MODO"

paso "Migrando y arrancando Laplace ($MODO)"
bash "$DIR/$MODO.sh" migrar
if [ "$CLOUDFLARE" = 1 ]; then
  paso "Iniciando Cloudflare Tunnel"
  bash "$DIR/cloudflare.sh" iniciar || aviso "Cloudflare no se inició; configúralo con ./termux/cloudflare.sh configurar"
fi
bash "$DIR/$MODO.sh" iniciar "${INICIAR_FLAGS[@]}" "${VERIFICAR_FLAGS[@]}" "${EXTRA_FLAGS[@]}"

if [ "$MODO" = "nativo" ]; then
  printf '\n%sLaplace está encendido.%s\n' "$V" "$N"
  echo "  web:      http://127.0.0.1:9001/"
  [ -f "$RAIZ/pwa/dist/index.html" ] && echo "  PWA:      http://127.0.0.1:9004/"
  echo "  agente:   http://127.0.0.1:9100/"
  echo "  cloudflare: ./termux/cloudflare.sh iniciar   (o usa --cloudflare al arrancar)"
  echo "  estado:   ./termux/nativo.sh estado"
  echo "  detener:  ./termux/nativo.sh detener"
fi
