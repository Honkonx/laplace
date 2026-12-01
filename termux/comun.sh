#!/data/data/com.termux/files/usr/bin/bash
# comun.sh — funciones compartidas por los scripts de termux/.
# No se ejecuta directamente: se carga con source desde cada script.

set -euo pipefail

TERMUX_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(cd "$TERMUX_DIR/.." && pwd)"
PREFIX="${PREFIX:-/data/data/com.termux/files/usr}"

if [ -t 1 ]; then
  V=$'\033[32m'; A=$'\033[33m'; R=$'\033[31m'; C=$'\033[36m'; N=$'\033[0m'
else
  V=""; A=""; R=""; C=""; N=""
fi

paso()  { printf '\n%s==> %s%s\n' "$C" "$1" "$N"; }
ok()    { printf '    %s[OK]%s %s\n' "$V" "$N" "$1"; }
aviso() { printf '    %s[AVISO]%s %s\n' "$A" "$N" "$1"; }
fallo() { printf '    %s[FALLO]%s %s\n' "$R" "$N" "$1" >&2; exit 1; }

uso() {
  local archivo="${1:-$0}"
  awk 'NR == 1 { next } /^set -euo pipefail$/ { exit } { print }' "$archivo" | sed 's/^# \{0,1\}//'
}

ACCION=""
ACCION_FIJADA=0
DISTRO="debian"
IMAGEN="debian:bookworm-slim"
CONTENEDOR="laplace"
SIN_ASISTENTE=0
REHACER=0
CON_NODE=0
CON_WEB=0
CON_ML=0
CON_PRUEBAS=0
CONFIGURAR=0
CREAR_ADMIN=0
ADMIN_USUARIO="laplace-admin"
LAN=0
SIN_AGENTE=0
VERIFICAR_CONFIG=0
VERIFICAR_SERVICIOS=0
VERIFICAR_TELEGRAM=0
VERIFICAR_JSON=0
SIN_VERIFICAR=0
INSTALL_FLAGS=()
INICIAR_FLAGS=()
VERIFICAR_FLAGS=()

fijar_accion() {
  local nueva="$1"
  if [ "$ACCION_FIJADA" = 1 ] && [ "$ACCION" != "$nueva" ]; then
    fallo "Elige una sola acción (ya elegiste '$ACCION')."
  fi
  ACCION="$nueva"
  ACCION_FIJADA=1
}

construir_flags() {
  INSTALL_FLAGS=()
  if [ "$REHACER" = 1 ]; then INSTALL_FLAGS+=(--rehacer); fi
  if [ "$CON_NODE" = 1 ]; then INSTALL_FLAGS+=(--con-node); elif [ "$CON_WEB" = 1 ]; then INSTALL_FLAGS+=(--con-web); fi
  if [ "$CON_ML" = 1 ]; then INSTALL_FLAGS+=(--con-ml); fi
  if [ "$CON_PRUEBAS" = 1 ]; then INSTALL_FLAGS+=(--con-pruebas); fi
  if [ "$SIN_ASISTENTE" = 1 ] || [ "$CONFIGURAR" = 1 ] || [ "$CREAR_ADMIN" = 1 ]; then
    INSTALL_FLAGS+=(--sin-asistente)
  fi
  INICIAR_FLAGS=()
  if [ "$LAN" = 1 ]; then INICIAR_FLAGS+=(--lan); fi
  if [ "$SIN_AGENTE" = 1 ]; then INICIAR_FLAGS+=(--sin-agente); fi
  VERIFICAR_FLAGS=()
  if [ "$VERIFICAR_CONFIG" = 1 ]; then VERIFICAR_FLAGS+=(--config); fi
  if [ "$VERIFICAR_SERVICIOS" = 1 ]; then VERIFICAR_FLAGS+=(--servicios); fi
  if [ "$VERIFICAR_TELEGRAM" = 1 ]; then VERIFICAR_FLAGS+=(--telegram); fi
  if [ "$VERIFICAR_JSON" = 1 ]; then VERIFICAR_FLAGS+=(--json); fi
  if [ "$SIN_AGENTE" = 1 ]; then VERIFICAR_FLAGS+=(--sin-agente); fi
}

parsear_flags() {
  while [ $# -gt 0 ]; do
    case "$1" in
      --distro)
        [ $# -ge 2 ] || fallo "Falta el valor de --distro."
        DISTRO="$2"; shift ;;
      --distro=*) DISTRO="${1#*=}" ;;
      --imagen)
        [ $# -ge 2 ] || fallo "Falta el valor de --imagen."
        IMAGEN="$2"; shift ;;
      --imagen=*) IMAGEN="${1#*=}" ;;
      --contenedor)
        [ $# -ge 2 ] || fallo "Falta el valor de --contenedor."
        CONTENEDOR="$2"; shift ;;
      --contenedor=*) CONTENEDOR="${1#*=}" ;;
      --admin-usuario)
        [ $# -ge 2 ] || fallo "Falta el valor de --admin-usuario."
        ADMIN_USUARIO="$2"; shift ;;
      --admin-usuario=*) ADMIN_USUARIO="${1#*=}" ;;
      --sin-asistente) SIN_ASISTENTE=1 ;;
      --rehacer) REHACER=1 ;;
      --con-node) CON_NODE=1 ;;
      --con-web) CON_WEB=1 ;;
      --con-ml) CON_ML=1 ;;
      --con-pruebas) CON_PRUEBAS=1 ;;
      --reconfigurar|--configurar) CONFIGURAR=1 ;;
      --crear-admin) CREAR_ADMIN=1 ;;
      --lan) LAN=1 ;;
      --sin-agente) SIN_AGENTE=1 ;;
      --config) VERIFICAR_CONFIG=1 ;;
      --servicios) VERIFICAR_SERVICIOS=1 ;;
      --telegram) VERIFICAR_TELEGRAM=1 ;;
      --json) VERIFICAR_JSON=1 ;;
      --sin-verificar) SIN_VERIFICAR=1 ;;
      --estado) fijar_accion estado ;;
      --iniciar) fijar_accion iniciar ;;
      --detener) fijar_accion detener ;;
      -h|--help) uso "${SCRIPT_USO:-$0}"; exit 0 ;;
      --) shift; break ;;
      -*) fallo "Opción desconocida: $1 (usa --help)" ;;
      *) fallo "Argumento desconocido: $1 (usa --help)" ;;
    esac
    shift
  done
  [ $# -eq 0 ] || fallo "Argumento desconocido: $1 (usa --help)"
  construir_flags
}

preparar_runtime() {
  local modo="$1"
  RT="$RAIZ/runtime-$modo"
  if [ -e "$RAIZ/runtime" ] && [ ! -L "$RAIZ/runtime" ]; then
    if [ -e "$RT" ]; then
      local respaldo="$RAIZ/runtime-antiguo-$(date +%Y%m%d-%H%M%S)"
      mv "$RAIZ/runtime" "$respaldo"
      aviso "runtime existente movido a $(basename "$respaldo")"
    else
      mv "$RAIZ/runtime" "$RT"
      ok "runtime existente reutilizado como runtime-$modo"
    fi
  fi
  if [ -L "$RT" ] && [ ! -e "$RT" ]; then
    rm -f "$RT"
  fi
  mkdir -p "$RT"
  ln -sfn "runtime-$modo" "$RAIZ/runtime"
}

modo_desde_runtime() {
  local actual
  actual="$(readlink "$RAIZ/runtime" 2>/dev/null || true)"
  case "$actual" in
    runtime-nativo) printf 'nativo\n' ;;
    runtime-proot) printf 'proot\n' ;;
    runtime-udocker) printf 'udocker\n' ;;
    *) printf 'nativo\n' ;;
  esac
}

mensaje_final() {
  local modo="$1"
  printf '\n%sListo.%s\n' "$V" "$N"
  echo "  encender:   ./termux/$modo.sh iniciar   (o ./termux/iniciar.sh $modo)"
  echo "  estado:     ./termux/$modo.sh estado"
  echo "  configurar: ./termux/$modo.sh configurar   |   admin: ./termux/$modo.sh admin"
  echo "  cloudflare: ./termux/cloudflare.sh configurar   (opcional)"
}
