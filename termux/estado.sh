#!/data/data/com.termux/files/usr/bin/bash
# estado.sh — muestra el estado de Laplace en el entorno indicado o actual.
#
# Uso:
#   ./termux/estado.sh [nativo|proot|udocker]
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$DIR/despachar.sh" estado "$@"
