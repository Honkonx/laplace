#!/data/data/com.termux/files/usr/bin/bash
# despachar.sh — envía una acción al script del entorno elegido.
#
# Uso:
#   ./termux/despachar.sh ACCION [nativo|proot|udocker] [opciones]
#   ./termux/despachar.sh [nativo|proot|udocker] [opciones]
#
# ACCION: instalar, iniciar, detener, estado, configurar, admin, logs, doctor, migrar, verificar, cloudflare.
# Si no se indica entorno, usa el runtime actual; para instalar, nativo.
#
set -euo pipefail

SCRIPT_USO="${BASH_SOURCE[0]}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$DIR/comun.sh"

if [ $# -eq 0 ]; then uso "$SCRIPT_USO"; exit 0; fi

case "$1" in
  -h|--help) uso "$SCRIPT_USO"; exit 0 ;;
  cloudflare|tunel|tunnel)
    shift
    case "${1:-}" in
      nativo|native|termux|proot|proot-distro|distro|udocker|docker|contenedor) shift ;;
    esac
    exec bash "$DIR/cloudflare.sh" "$@"
    ;;
  instalar|iniciar|detener|estado|configurar|admin|logs|doctor|migrar|verificar)
    accion="$1"; shift
    modo=""
    if [ $# -gt 0 ]; then
      case "$1" in
        nativo|native|termux) modo=nativo; shift ;;
        proot|proot-distro|distro) modo=proot; shift ;;
        udocker|docker|contenedor) modo=udocker; shift ;;
      esac
    fi
    if [ -z "$modo" ]; then
      if [ "$accion" = instalar ]; then
        modo=nativo
      else
        modo="$(modo_desde_runtime)"
      fi
    fi
    exec bash "$DIR/$modo.sh" "$accion" "$@"
    ;;
  nativo|native|termux|proot|proot-distro|distro|udocker|docker|contenedor)
    case "$1" in
      nativo|native|termux) modo=nativo ;;
      proot|proot-distro|distro) modo=proot ;;
      udocker|docker|contenedor) modo=udocker ;;
    esac
    shift
    exec bash "$DIR/$modo.sh" "$@"
    ;;
  *) fallo "Acción o modo desconocido: $1 (usa --help)" ;;
esac
