#!/data/data/com.termux/files/usr/bin/bash
# vigilar.sh — supervisor para dejar Laplace encendido semanas: comprueba la salud, reinicia si falla, anota una línea de métricas por vuelta y rota los registros.
#
# Uso:
#   ./termux/vigilar.sh iniciar     lo deja corriendo en segundo plano (con wake-lock si Termux:API lo ofrece)
#   ./termux/vigilar.sh detener     lo detiene
#   ./termux/vigilar.sh estado      dice si corre y muestra las últimas líneas y los reinicios de las últimas 24 h
#   ./termux/vigilar.sh una-vez     hace una sola vuelta de comprobación (la usan las pruebas)
#   ./termux/vigilar.sh rotar       rota los registros que pasen del tope
#
# Cada vuelta añade una línea a backend/logs/vigilante.csv (hora UTC, estado y milisegundos del backend y del agente, memoria, disco libre, batería, reinicios)
# y los eventos (reinicios, límites) a backend/logs/vigilante.log. El informe del mes sale de ese CSV: python backend/scripts/informe_vigilante.py
#
# Variables opcionales: LAPLACE_VIGILANTE_INTERVALO (segundos entre vueltas, 60), LAPLACE_VIGILANTE_FALLOS (vueltas seguidas con fallo antes de reiniciar, 3),
# LAPLACE_VIGILANTE_REINICIOS_HORA (tope de reinicios por hora, 6), LAPLACE_VIGILANTE_GRACIA (segundos sin contar fallos tras un reinicio, 120),
# LAPLACE_VIGILANTE_AGENTE (0 para no vigilar el agente), LAPLACE_LOG_MAX_MB (tope por registro antes de rotarlo, 10), LAPLACE_PUERTO_BACKEND (9001),
# LAPLACE_PUERTO_AGENTE (9100), LAPLACE_REINICIO_CMD (orden de reinicio; por omisión detener.sh y luego iniciar.sh),
# LAPLACE_RESPALDO_DIARIO (1 para respaldar la base a las 04:00 UTC en LAPLACE_RESPALDO_DIR, por omisión ~/laplace-respaldos; apagado por omisión).
#
set -euo pipefail

SCRIPT_USO="${BASH_SOURCE[0]}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$DIR/comun.sh"

PIDS="$RAIZ/runtime/pids"
LOGS="$RAIZ/backend/logs"
EST="$RAIZ/runtime/vigilante"
CSV="$LOGS/vigilante.csv"
EVENTOS="$LOGS/vigilante.log"
PID_VIG="$PIDS/vigilante.pid"
PUERTO_BACKEND="${LAPLACE_PUERTO_BACKEND:-9001}"
PUERTO_AGENTE="${LAPLACE_PUERTO_AGENTE:-9100}"
INTERVALO="${LAPLACE_VIGILANTE_INTERVALO:-60}"
FALLOS_MAX="${LAPLACE_VIGILANTE_FALLOS:-3}"
REINICIOS_HORA="${LAPLACE_VIGILANTE_REINICIOS_HORA:-6}"
GRACIA="${LAPLACE_VIGILANTE_GRACIA:-120}"
VIGILAR_AGENTE="${LAPLACE_VIGILANTE_AGENTE:-1}"
LOG_MAX_MB="${LAPLACE_LOG_MAX_MB:-10}"

preparar() { mkdir -p "$PIDS" "$LOGS" "$EST"; }
ahora_utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }
evento() { printf '%s %s\n' "$(ahora_utc)" "$*" >> "$EVENTOS"; }
entero() { local v="${1:-0}"; case "$v" in ''|*[!0-9]*) v=0 ;; esac; printf '%s' "$v"; }
leer_n() { if [ -f "$1" ]; then entero "$(head -n 1 "$1" 2>/dev/null || true)"; else printf '0'; fi; }

# Una petición a /health: imprime «código milisegundos» (000 si no responde).
sondear() {
  local salida codigo seg ms
  salida="$(curl -s -o /dev/null -m 8 -w '%{http_code} %{time_total}' "$1" 2>/dev/null || true)"
  codigo="${salida%% *}"; seg="${salida#* }"
  [ -n "$codigo" ] || codigo=000
  seg="${seg/,/.}"
  ms="$(awk -v s="${seg:-0}" 'BEGIN { printf "%d", s * 1000 }' 2>/dev/null || printf '0')"
  printf '%s %s\n' "$codigo" "$ms"
}

# Memoria residente en MB del proceso de un servicio (vacío si no hay PID o no se puede leer).
rss_mb() {
  local pid=""
  [ -f "$PIDS/$1.pid" ] && pid="$(head -n 1 "$PIDS/$1.pid" 2>/dev/null || true)"
  if [ -n "$pid" ] && [ -r "/proc/$pid/status" ]; then
    awk '/^VmRSS:/ { printf "%d", $2 / 1024 }' "/proc/$pid/status" 2>/dev/null || true
  fi
}

# Batería «porcentaje,temperatura°C»: Termux:API si está, y si no el sistema de archivos de Android.
bateria() {
  local pct="" temp="" j="" t=""
  if command -v termux-battery-status >/dev/null 2>&1; then
    j="$(termux-battery-status 2>/dev/null || true)"
    pct="$(printf '%s\n' "$j" | sed -n 's/.*"percentage": *\([0-9]*\).*/\1/p' | head -n 1)"
    temp="$(printf '%s\n' "$j" | sed -n 's/.*"temperature": *\([0-9.]*\).*/\1/p' | head -n 1)"
  fi
  if [ -z "$pct" ] && [ -r /sys/class/power_supply/battery/capacity ]; then pct="$(cat /sys/class/power_supply/battery/capacity 2>/dev/null || true)"; fi
  if [ -z "$temp" ] && [ -r /sys/class/power_supply/battery/temp ]; then
    t="$(cat /sys/class/power_supply/battery/temp 2>/dev/null || true)"
    if [ -n "$t" ]; then temp="$(awk -v t="$t" 'BEGIN { printf "%.1f", t / 10 }')"; fi
  fi
  printf '%s,%s' "$pct" "$temp"
}

disco_libre_mb() { df -Pk "$RAIZ" 2>/dev/null | awk 'NR == 2 { printf "%d", $4 / 1024 }' || true; }

reinicios_total() { if [ -f "$EST/reinicios.log" ]; then wc -l < "$EST/reinicios.log" | tr -d ' '; else printf '0'; fi; }

reiniciar() {
  local motivo="$1" ahora n
  ahora="$(date +%s)"
  n="$(awk -v a="$ahora" '$1 > a - 3600' "$EST/reinicios.log" 2>/dev/null | wc -l | tr -d ' ' || true)"
  if [ "$(entero "$n")" -ge "$REINICIOS_HORA" ]; then
    evento "SIN_REINICIO tope_por_hora=$REINICIOS_HORA motivo=$motivo"
    return 0
  fi
  evento "REINICIO motivo=$motivo"
  printf '%s\n' "$ahora" >> "$EST/reinicios.log"
  if [ -n "${LAPLACE_REINICIO_CMD:-}" ]; then
    bash -c "$LAPLACE_REINICIO_CMD" >> "$EVENTOS" 2>&1 || evento "REINICIO_FALLO"
  else
    bash "$TERMUX_DIR/detener.sh" >> "$EVENTOS" 2>&1 || true
    sleep 3
    bash "$TERMUX_DIR/iniciar.sh" >> "$EVENTOS" 2>&1 || evento "REINICIO_FALLO"
  fi
  printf '0\n' > "$EST/fallos_backend"; printf '0\n' > "$EST/fallos_agente"
  printf '%s\n' "$((ahora + GRACIA))" > "$EST/gracia_hasta"
}

# Cuenta vueltas seguidas con fallo de un servicio; al llegar al máximo pide el reinicio. En la gracia posterior a un reinicio no cuenta.
evaluar_salud() {
  local servicio="$1" codigo="$2" archivo="$EST/fallos_$1" n
  if [ "$codigo" = 200 ]; then printf '0\n' > "$archivo"; return 0; fi
  if [ "$(date +%s)" -lt "$(leer_n "$EST/gracia_hasta")" ]; then return 0; fi
  n=$(( $(leer_n "$archivo") + 1 ))
  printf '%s\n' "$n" > "$archivo"
  evento "FALLO servicio=$servicio http=$codigo seguidos=$n"
  if [ "$n" -ge "$FALLOS_MAX" ]; then reiniciar "$servicio sin responder $n vueltas (http $codigo)"; fi
}

# Rota (copia y vacía) los registros que pasan del tope y conserva dos generaciones. El CSV del vigilante no se rota: es la base del informe del mes.
rotar() {
  local f bytes tope=$(( LOG_MAX_MB * 1024 * 1024 ))
  for f in "$LOGS"/*.log; do
    [ -f "$f" ] || continue
    bytes="$(wc -c < "$f" | tr -d ' ')"
    if [ "$(entero "$bytes")" -gt "$tope" ]; then
      [ -f "$f.1" ] && mv -f "$f.1" "$f.2"
      cp -f "$f" "$f.1" && : > "$f"
      evento "ROTADO $(basename "$f") ${bytes}B"
    fi
  done
}

respaldo_diario() {
  [ "${LAPLACE_RESPALDO_DIARIO:-0}" = 1 ] || return 0
  [ "$(date -u +%H)" = 04 ] || return 0
  local marca py destino
  marca="$EST/respaldo_$(date -u +%F)"
  [ -e "$marca" ] && return 0
  : > "$marca"
  py="$RAIZ/runtime/venv/bin/python"; [ -x "$py" ] || py=python3
  destino="${LAPLACE_RESPALDO_DIR:-$HOME/laplace-respaldos}"
  if ( cd "$RAIZ" && "$py" backend/scripts/backup_laplace.py --destino "$destino" --retencion 7 ) >> "$EVENTOS" 2>&1; then
    evento "RESPALDO_OK $destino"
  else
    evento "RESPALDO_FALLO $destino"
  fi
}

una_vez() {
  preparar
  command -v curl >/dev/null 2>&1 || fallo "Falta curl (pkg install curl)."
  [ -f "$CSV" ] || printf 'ts_utc,backend_http,backend_ms,agente_http,agente_ms,rss_backend_mb,rss_agente_mb,disco_libre_mb,bateria_pct,bateria_c,reinicios_total\n' > "$CSV"
  local bh bm ah am
  read -r bh bm <<< "$(sondear "http://127.0.0.1:$PUERTO_BACKEND/health")"
  ah=""; am=""
  if [ "$VIGILAR_AGENTE" != 0 ]; then read -r ah am <<< "$(sondear "http://127.0.0.1:$PUERTO_AGENTE/health")"; fi
  printf '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n' "$(ahora_utc)" "$bh" "$bm" "$ah" "$am" "$(rss_mb backend)" "$(rss_mb agente)" "$(disco_libre_mb)" "$(bateria)" "$(reinicios_total)" >> "$CSV"
  evaluar_salud backend "$bh"
  if [ "$VIGILAR_AGENTE" != 0 ]; then evaluar_salud agente "$ah"; fi
  rotar
  respaldo_diario
}

bucle() {
  preparar
  evento "VIGILANTE_INICIA intervalo=${INTERVALO}s fallos_max=$FALLOS_MAX"
  while [ ! -e "$EST/detener" ]; do
    una_vez || evento "VUELTA_CON_ERROR"
    sleep "$INTERVALO"
  done
  rm -f "$EST/detener"
  evento "VIGILANTE_TERMINA"
}

vivo() { [ -f "$PID_VIG" ] && kill -0 "$(head -n 1 "$PID_VIG")" 2>/dev/null; }

iniciar() {
  preparar
  if vivo; then ok "El vigilante ya corre (PID $(head -n 1 "$PID_VIG"))."; return 0; fi
  rm -f "$EST/detener"
  if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock || aviso "termux-wake-lock falló."
  else
    aviso "Sin termux-wake-lock (app Termux:API): el aparato puede suspender el procesador."
  fi
  nohup bash "$DIR/vigilar.sh" bucle >> "$LOGS/vigilante.out.log" 2>&1 &
  echo $! > "$PID_VIG"
  ok "Vigilante encendido (PID $!). Anota en $CSV cada ${INTERVALO}s."
}

detener() {
  preparar
  if vivo; then
    kill "$(head -n 1 "$PID_VIG")" 2>/dev/null || true
    rm -f "$PID_VIG"
    ok "Vigilante detenido."
  else
    rm -f "$PID_VIG"
    aviso "El vigilante no estaba corriendo."
  fi
}

estado() {
  preparar
  if vivo; then ok "El vigilante corre (PID $(head -n 1 "$PID_VIG"))."; else aviso "El vigilante NO corre."; fi
  local ahora n24
  ahora="$(date +%s)"
  n24="$(awk -v a="$ahora" '$1 > a - 86400' "$EST/reinicios.log" 2>/dev/null | wc -l | tr -d ' ' || true)"
  printf 'Reinicios en las últimas 24 h: %s (total: %s)\n' "$(entero "$n24")" "$(reinicios_total)"
  if [ -f "$CSV" ]; then printf 'Últimas vueltas:\n'; tail -n 3 "$CSV"; fi
  if [ -f "$EVENTOS" ]; then printf 'Últimos eventos:\n'; tail -n 5 "$EVENTOS"; fi
}

case "${1:-}" in
  iniciar) iniciar ;;
  detener) detener ;;
  estado) estado ;;
  una-vez) una_vez ;;
  rotar) preparar; rotar ;;
  bucle) bucle ;;
  -h|--help|"") uso "$SCRIPT_USO" ;;
  *) fallo "Acción desconocida: $1 (usa --help)" ;;
esac
