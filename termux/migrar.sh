#!/data/data/com.termux/files/usr/bin/bash
# migrar.sh — prepara .env y aplica las migraciones de la base de datos.
#
# Uso:
#   ./termux/migrar.sh [nativo|proot|udocker]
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
exec bash "$DIR/despachar.sh" migrar "$@"
