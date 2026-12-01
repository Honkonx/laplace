#!/data/data/com.termux/files/usr/bin/bash
# admin.sh — crea el administrador web si no hay ninguno.
#
# Uso:
#   ./termux/admin.sh [nativo|proot|udocker] [--admin-usuario N]
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$DIR/despachar.sh" admin "$@"
