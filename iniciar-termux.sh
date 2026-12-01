#!/data/data/com.termux/files/usr/bin/bash
# iniciar-termux.sh — enciende Laplace en Termux: migra, arranca el backend y el agente, y verifica.
# Es un atajo de termux/iniciar-todo.sh, igual que iniciar.sh lo es en Linux.
#
# Uso:
#   ./iniciar-termux.sh [nativo|proot|udocker] [--cloudflare] [opciones de termux/iniciar-todo.sh]
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$DIR/termux/iniciar-todo.sh" "$@"
