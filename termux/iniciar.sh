#!/data/data/com.termux/files/usr/bin/bash
# iniciar.sh — enciende Laplace en el entorno indicado o en el runtime actual.
#
# Uso:
#   ./termux/iniciar.sh [nativo|proot|udocker] [--lan] [--sin-agente]
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$DIR/despachar.sh" iniciar "$@"
