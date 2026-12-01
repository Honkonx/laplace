#!/data/data/com.termux/files/usr/bin/bash
# verificar.sh — comprueba configuración y servicios de Laplace.
#
# Uso:
#   ./termux/verificar.sh [nativo|proot|udocker] [--config|--servicios] [--telegram] [--json] [--sin-agente]
#
# Sin --config ni --servicios revisa ambos. --telegram prueba los tokens con getMe.
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
case "${1:-}" in
  -h|--help)
    # shellcheck source=comun.sh
    source "$DIR/comun.sh"
    uso "$0"
    exit 0
    ;;
esac
exec bash "$DIR/despachar.sh" verificar "$@"
