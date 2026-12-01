#!/data/data/com.termux/files/usr/bin/bash
# detener.sh — apaga los servicios de Laplace en el entorno indicado o actual.
#
# Uso:
#   ./termux/detener.sh [nativo|proot|udocker]
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$DIR/despachar.sh" detener "$@"
