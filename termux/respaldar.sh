#!/data/data/com.termux/files/usr/bin/bash
# respaldar.sh — respaldo consistente de la base (API de respaldo de SQLite, comprimido, con huella SHA-256) y conserva los más recientes.
#
# Uso:
#   ./termux/respaldar.sh [--destino CARPETA] [--retencion N]
#
# Por omisión guarda en ~/laplace-respaldos y conserva 7. Es manual: el vigilante solo lo hace a diario si LAPLACE_RESPALDO_DIARIO=1.
# Para verificar un respaldo: python backend/scripts/backup_laplace.py --verificar ARCHIVO.db.gz
#
set -euo pipefail

SCRIPT_USO="${BASH_SOURCE[0]}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$DIR/comun.sh"

DESTINO="${LAPLACE_RESPALDO_DIR:-$HOME/laplace-respaldos}"
RETENCION=7
while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) uso "$SCRIPT_USO"; exit 0 ;;
    --destino) DESTINO="${2:?Falta la carpeta}"; shift 2 ;;
    --retencion) RETENCION="${2:?Falta el número}"; shift 2 ;;
    *) fallo "Opción desconocida: $1 (usa --help)" ;;
  esac
done

PY="$RAIZ/runtime/venv/bin/python"
[ -x "$PY" ] || PY=python3
( cd "$RAIZ" && "$PY" backend/scripts/backup_laplace.py --destino "$DESTINO" --retencion "$RETENCION" ) || fallo "El respaldo falló."
ok "Respaldo en $DESTINO (se conservan los $RETENCION más recientes)."
