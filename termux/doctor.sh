#!/data/data/com.termux/files/usr/bin/bash
# doctor.sh — ejecuta el diagnóstico de Laplace en el entorno indicado o actual.
#
# Uso:
#   ./termux/doctor.sh [nativo|proot|udocker]
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$DIR/despachar.sh" doctor "$@"
