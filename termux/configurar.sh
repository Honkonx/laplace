#!/data/data/com.termux/files/usr/bin/bash
# configurar.sh — abre la configuración de APIs/proveedores de Laplace.
#
# Uso:
#   ./termux/configurar.sh [nativo|proot|udocker]
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$DIR/despachar.sh" configurar "$@"
