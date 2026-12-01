#!/data/data/com.termux/files/usr/bin/bash
# logs.sh — muestra los logs de Laplace en el entorno indicado o actual.
#
# Uso:
#   ./termux/logs.sh [nativo|proot|udocker]
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$DIR/despachar.sh" logs "$@"
