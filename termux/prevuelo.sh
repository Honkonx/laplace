#!/data/data/com.termux/files/usr/bin/bash
# prevuelo.sh — lista de comprobación antes de dejar Laplace encendido semanas: entorno, claves mínimas, base de datos, disco, red, hora y herramientas.
#
# Uso:
#   ./termux/prevuelo.sh
#
# Imprime OK, AVISO o FALLO por cada punto y sale con 1 si hay algún FALLO. No imprime nunca el valor de una clave: solo si está definida.
# Variables opcionales: LAPLACE_PREVUELO_SIN_RED=1 (omite las comprobaciones de red y de hora, para pruebas sin conexión).
#
set -euo pipefail

SCRIPT_USO="${BASH_SOURCE[0]}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$DIR/comun.sh"

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then uso "$SCRIPT_USO"; exit 0; fi

FALLOS=0
AVISOS=0
mal()  { printf '    %s[FALLO]%s %s\n' "$R" "$N" "$1"; FALLOS=$((FALLOS + 1)); }
avis() { printf '    %s[AVISO]%s %s\n' "$A" "$N" "$1"; AVISOS=$((AVISOS + 1)); }

ENV="$RAIZ/.env"
PY="$RAIZ/runtime/venv/bin/python"

# ¿La variable $1 está definida (no vacía) en el .env? Nunca imprime su valor.
definida() { [ -f "$ENV" ] && grep -Eq "^[[:space:]]*$1[[:space:]]*=[[:space:]]*[^[:space:]#]" "$ENV"; }

paso "Aparato y entorno"
arq="$(uname -m 2>/dev/null || echo desconocida)"
case "$arq" in aarch64|arm64) ok "arquitectura $arq" ;; *) avis "arquitectura $arq (los scripts se probaron en aarch64)" ;; esac
if [ -x "$PY" ] && "$PY" -c 'import sys, ssl, sqlite3' >/dev/null 2>&1; then
  ok "Python del runtime: $("$PY" --version 2>&1)"
else
  mal "No hay Python del runtime que importe ssl y sqlite3 (corre ./termux/instalar.sh)."
fi
libre="$(df -Pk "$RAIZ" 2>/dev/null | awk 'NR == 2 { printf "%d", $4 / 1024 }' || echo 0)"
if [ "${libre:-0}" -ge 3000 ]; then ok "espacio libre ${libre} MB"
elif [ "${libre:-0}" -ge 1500 ]; then avis "espacio libre ${libre} MB (se recomiendan 3000 MB o más para un mes de registros y respaldos)"
else mal "espacio libre ${libre} MB (menos de 1500)"; fi

paso "Configuración (.env)"
if [ ! -f "$ENV" ]; then
  mal "No existe .env (corre ./termux/configurar.sh)."
else
  ok ".env presente"
  if definida TELEGRAM_BOT_TOKEN; then ok "TELEGRAM_BOT_TOKEN definida (usa un bot propio de este aparato: un token no puede estar encendido en dos máquinas a la vez)"
  else mal "Falta TELEGRAM_BOT_TOKEN (sin ella el bot principal no arranca)."; fi
  ia=0
  for v in OLLAMA_API_KEY GROQ_API_KEY GOOGLE_API_KEY OPENROUTER_API_KEY ANTHROPIC_API_KEY; do definida "$v" && ia=$((ia + 1)) || true; done
  if [ "$ia" -ge 1 ]; then ok "$ia clave(s) de IA definida(s)"; else avis "Ninguna clave de IA definida (el análisis cae a solo estadística)."; fi
  for v in THE_ODDS_API_KEY LIVESCORE6_KEY SPORTS_API_KEY FOOTBALL_DATA_KEY BSD_API_KEY; do
    if definida "$v"; then ok "$v definida"; else avis "$v sin definir (esa fuente no se usará)"; fi
  done
  if definida OPS_LATIDO_EXTERNO_URL; then ok "latido externo configurado (OPS_LATIDO_EXTERNO_URL)"; else avis "Sin OPS_LATIDO_EXTERNO_URL: nadie te avisará desde fuera si el aparato se queda sin red o sin energía."; fi
fi

paso "Base de datos"
BD="$RAIZ/backend/db/bot_deportivo.db"
if [ ! -f "$BD" ]; then
  avis "No hay base en backend/db/bot_deportivo.db (se creará vacía al arrancar; copia el paquete del móvil si quieres llevar el historial)."
elif [ -x "$PY" ]; then
  if ( cd "$RAIZ" && "$PY" -c "import sqlite3,sys; c=sqlite3.connect('file:backend/db/bot_deportivo.db?mode=ro', uri=True); sys.exit(0 if c.execute('pragma quick_check').fetchone()[0]=='ok' else 1)" ) >/dev/null 2>&1; then
    ok "quick_check de la base: ok"
  else
    mal "La base no pasa quick_check."
  fi
  actual="$( cd "$RAIZ" && "$PY" -m alembic -c backend/api/alembic.ini current 2>/dev/null | tail -n 1 || true )"
  case "$actual" in *"(head)"*) ok "migraciones al día" ;; *) avis "migraciones no al día o no comprobables ($actual): al arrancar se aplican las pendientes." ;; esac
fi

paso "Red y hora"
if [ "${LAPLACE_PREVUELO_SIN_RED:-0}" = 1 ]; then
  avis "red y hora omitidas (LAPLACE_PREVUELO_SIN_RED=1)"
elif ! command -v curl >/dev/null 2>&1; then
  mal "Falta curl (pkg install curl)."
else
  cab="$(curl -sI -m 10 https://api.telegram.org 2>/dev/null || true)"
  if [ -n "$cab" ]; then
    ok "hay salida a internet"
    fecha="$(printf '%s\n' "$cab" | sed -n 's/^[Dd]ate: *//p' | tr -d '\r' | head -n 1)"
    remoto="$(date -u -d "$fecha" +%s 2>/dev/null || true)"
    if [ -n "$remoto" ]; then
      dif=$(( $(date -u +%s) - remoto )); [ "$dif" -lt 0 ] && dif=$(( -dif ))
      if [ "$dif" -le 120 ]; then ok "reloj sincronizado (diferencia ${dif} s)"; else mal "el reloj difiere ${dif} s de la red: activa la hora automática (todo se guarda en UTC)."; fi
    else
      avis "no se pudo comparar la hora con la red."
    fi
  else
    mal "Sin salida a internet (api.telegram.org no responde)."
  fi
fi

paso "Herramientas para un mes seguido"
if command -v termux-wake-lock >/dev/null 2>&1; then ok "termux-wake-lock disponible"; else avis "Falta Termux:API (termux-wake-lock, termux-battery-status)."; fi
if [ -d "$HOME/.termux/boot" ]; then ok "carpeta de Termux:Boot presente"; else avis "Sin ~/.termux/boot: instala y abre Termux:Boot para el arranque automático (./termux/instalar-arranque.sh)."; fi
if [ -f "${LAPLACE_BOOT_DIR:-$HOME/.termux/boot}/laplace.sh" ]; then ok "arranque automático instalado"; else avis "Arranque automático sin instalar (./termux/instalar-arranque.sh instalar)."; fi
if curl -s -o /dev/null -m 5 -w '%{http_code}' "http://127.0.0.1:${LAPLACE_PUERTO_BACKEND:-9001}/health" 2>/dev/null | grep -q '^200$'; then ok "el backend ya responde"; else avis "el backend no responde ahora (normal si aún no lo has encendido)."; fi

printf '\n%sResultado:%s %s fallo(s), %s aviso(s).\n' "$C" "$N" "$FALLOS" "$AVISOS"
if [ "$FALLOS" -gt 0 ]; then exit 1; fi
