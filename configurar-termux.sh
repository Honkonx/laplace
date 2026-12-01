#!/data/data/com.termux/files/usr/bin/bash
# configurar-termux.sh — configura Laplace en Termux: claves, administrador y verificación.
# Es un atajo de termux/configurar-todo.sh, igual que configurar.sh lo es en Linux.
#
# Uso:
#   ./configurar-termux.sh [nativo|proot|udocker] [opciones de termux/configurar-todo.sh]
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$DIR/termux/configurar-todo.sh" "$@"
