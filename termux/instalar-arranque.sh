#!/data/data/com.termux/files/usr/bin/bash
# instalar-arranque.sh — hace que Laplace y su vigilante arranquen solos cuando el aparato se reinicia (requiere la app Termux:Boot, abierta al menos una vez).
#
# Uso:
#   ./termux/instalar-arranque.sh instalar    escribe ~/.termux/boot/laplace.sh
#   ./termux/instalar-arranque.sh quitar      lo borra
#   ./termux/instalar-arranque.sh estado      dice si está instalado
#
# Variables opcionales: LAPLACE_BOOT_DIR (carpeta de Termux:Boot, por omisión ~/.termux/boot) y
# LAPLACE_ARRANQUE_ESPERA (segundos que espera el script de arranque a que haya red, 30).
#
set -euo pipefail

SCRIPT_USO="${BASH_SOURCE[0]}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$DIR/comun.sh"

BOOT_DIR="${LAPLACE_BOOT_DIR:-$HOME/.termux/boot}"
DESTINO="$BOOT_DIR/laplace.sh"

instalar() {
  mkdir -p "$BOOT_DIR"
  {
    printf '#!/data/data/com.termux/files/usr/bin/bash\n'
    printf '# Generado por termux/instalar-arranque.sh: arranca Laplace tras reiniciar el aparato.\n'
    printf 'termux-wake-lock 2>/dev/null || true\n'
    printf 'sleep %s\n' "${LAPLACE_ARRANQUE_ESPERA:-30}"
    printf 'cd %q || exit 1\n' "$RAIZ"
    printf 'mkdir -p backend/logs\n'
    printf 'bash termux/iniciar.sh >> backend/logs/arranque.log 2>&1\n'
    printf 'bash termux/vigilar.sh iniciar >> backend/logs/arranque.log 2>&1\n'
  } > "$DESTINO"
  chmod +x "$DESTINO"
  ok "Arranque instalado en $DESTINO"
  if [ ! -d "$HOME/.termux/boot" ] || ! command -v termux-wake-lock >/dev/null 2>&1; then
    aviso "Instala las apps Termux:Boot y Termux:API (misma fuente que Termux) y abre Termux:Boot una vez, o el aparato no lo ejecutará al reiniciar."
  fi
}

quitar() {
  if [ -f "$DESTINO" ]; then rm -f "$DESTINO"; ok "Arranque retirado ($DESTINO)."; else aviso "No había arranque instalado."; fi
}

estado() {
  if [ -f "$DESTINO" ]; then ok "Arranque instalado: $DESTINO"; else aviso "Arranque NO instalado."; fi
}

case "${1:-}" in
  instalar) instalar ;;
  quitar) quitar ;;
  estado) estado ;;
  -h|--help|"") uso "$SCRIPT_USO" ;;
  *) fallo "Acción desconocida: $1 (usa --help)" ;;
esac
