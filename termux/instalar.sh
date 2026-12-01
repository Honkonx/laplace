#!/data/data/com.termux/files/usr/bin/bash
# instalar.sh — instala/actualiza Laplace en el entorno indicado.
#
# Uso:
#   ./termux/instalar.sh [nativo|proot|udocker] [opciones]
#
# Si no se indica entorno, usa nativo.
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
case "${1:-}" in
  nativo|native|termux|proot|proot-distro|distro|udocker|docker|contenedor) ;;
  *) set -- nativo "$@" ;;
esac
exec bash "$DIR/despachar.sh" instalar "$@"
