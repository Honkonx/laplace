#!/usr/bin/env bash
# Instala las unidades de systemd de Laplace (backend, PWA y agente) en Debian y derivadas.
#
#   ./instalar_servicios.sh --usuario    unidades de USUARIO (~/.config/systemd/user): sin sudo, sin endurecimiento; sirve para probar y para un equipo personal
#   sudo ./instalar_servicios.sh --sistema   unidades del SISTEMA con un usuario propio sin privilegios (`laplace`), endurecidas, que arrancan con el equipo
#   ./instalar_servicios.sh --quitar-usuario | --quitar-sistema   las desactiva y las borra (no toca el repositorio ni la base)
#   ./instalar_servicios.sh --ver        imprime las unidades que generaría, sin instalar nada
#   --con-respaldo                       además habilita el temporizador del respaldo diario de la base (por defecto queda instalado pero apagado)
#
# Opciones: --raiz RUTA   carpeta de Laplace (por defecto, la de este script: ../..)
# Requisitos: haber corrido ./instalar.sh (crea runtime/venv y el .env). Este script NO enciende nada por su cuenta: dice el comando para hacerlo.
# Los servicios solo escuchan en 127.0.0.1; para abrirlos a internet hace falta un proxy o un túnel (docs/deploy/DEBIAN.md).
set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(cd "$AQUI/../.." && pwd)"
MODO=""; CON_RESPALDO=0
while [ $# -gt 0 ]; do
  case "$1" in
    --usuario|--sistema|--quitar-usuario|--quitar-sistema|--ver) MODO="$1" ;;
    --con-respaldo) CON_RESPALDO=1 ;;
    --raiz) shift; RAIZ="$(cd "$1" 2>/dev/null && pwd || echo "$1")" ;;
    -h|--help) sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Opción desconocida: $1 (usa --help)" >&2; exit 2 ;;
  esac
  shift
done
[ -n "$MODO" ] || { echo "Falta el modo: --usuario, --sistema, --quitar-usuario, --quitar-sistema o --ver (usa --help)" >&2; exit 2; }

UNIDADES=(laplace-backend.service laplace-pwa.service laplace-agente.service laplace.target laplace-backup.service laplace-backup.timer)

# Rellena una plantilla según el modo (sistema o usuario).
generar() {  # plantilla modo(sistema|usuario)
  local plantilla="$1" modo="$2" entorno endurecimiento objetivo
  if [ "$modo" = sistema ]; then
    entorno="/etc/laplace/laplace.env"
    objetivo="multi-user.target"
    endurecimiento="User=laplace
Group=laplace
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectControlGroups=true
RestrictSUIDSGID=true
ReadWritePaths=$RAIZ"
  else
    entorno="$RAIZ/laplace.env"
    objetivo="default.target"
    endurecimiento=""
  fi
  sed -e "s#@RAIZ@#$RAIZ#g" -e "s#@ENTORNO@#$entorno#g" -e "s#@OBJETIVO@#$objetivo#g" "$AQUI/$plantilla" \
    | awk -v e="$endurecimiento" '{ if ($0 == "@ENDURECIMIENTO@") { if (e != "") print e } else print }'
}

comprobar_instalado() {
  [ -x "$RAIZ/runtime/venv/bin/python" ] || { echo "Falta $RAIZ/runtime/venv: corre primero ./instalar.sh" >&2; exit 1; }
}

case "$MODO" in
  --ver)
    for u in "${UNIDADES[@]}"; do echo "# ===== $u (modo sistema) ====="; generar "$u" sistema; done ;;
  --usuario)
    comprobar_instalado
    destino="$HOME/.config/systemd/user"; mkdir -p "$destino"
    for u in "${UNIDADES[@]}"; do generar "$u" usuario > "$destino/$u"; done
    systemctl --user daemon-reload
    systemctl --user enable laplace-backend.service laplace-pwa.service laplace-agente.service laplace.target >/dev/null 2>&1 || true
    [ "$CON_RESPALDO" = 1 ] && systemctl --user enable --now laplace-backup.timer && echo "Respaldo diario habilitado (laplace-backup.timer)."
    echo "Unidades de usuario instaladas en $destino."
    echo "Encender:   systemctl --user start laplace.target"
    echo "Estado:     systemctl --user status laplace-backend laplace-agente"
    echo "Registros:  journalctl --user -u laplace-backend -f"
    echo "Que sigan activas sin sesión abierta:  sudo loginctl enable-linger \"\$USER\"" ;;
  --sistema)
    [ "$(id -u)" -eq 0 ] || { echo "El modo --sistema necesita root (sudo)." >&2; exit 1; }
    comprobar_instalado
    id laplace >/dev/null 2>&1 || useradd --system --home-dir "$RAIZ" --shell /usr/sbin/nologin laplace
    install -d -m 750 -o root -g laplace /etc/laplace
    [ -f /etc/laplace/laplace.env ] || install -m 640 -o root -g laplace /dev/null /etc/laplace/laplace.env
    chown -R laplace:laplace "$RAIZ/backend/db" "$RAIZ/backend/logs" "$RAIZ/runtime" 2>/dev/null || true
    [ -f "$RAIZ/.env" ] && chown laplace:laplace "$RAIZ/.env" && chmod 600 "$RAIZ/.env"
    for u in "${UNIDADES[@]}"; do generar "$u" sistema > "/etc/systemd/system/$u"; done
    [ -d /etc/logrotate.d ] && sed "s#@RAIZ@#$RAIZ#g" "$AQUI/laplace.logrotate" > /etc/logrotate.d/laplace
    systemctl daemon-reload
    systemctl enable laplace-backend.service laplace-pwa.service laplace-agente.service laplace.target
    [ "$CON_RESPALDO" = 1 ] && systemctl enable --now laplace-backup.timer && echo "Respaldo diario habilitado (laplace-backup.timer)."
    echo "Unidades del sistema instaladas. Encender: sudo systemctl start laplace.target"
    echo "Registros: journalctl -u laplace-backend -f" ;;
  --quitar-usuario)
    systemctl --user disable --now laplace.target laplace-backend.service laplace-pwa.service laplace-agente.service laplace-backup.timer 2>/dev/null || true
    for u in "${UNIDADES[@]}"; do rm -f "$HOME/.config/systemd/user/$u"; done
    systemctl --user daemon-reload; echo "Unidades de usuario quitadas." ;;
  --quitar-sistema)
    [ "$(id -u)" -eq 0 ] || { echo "El modo --quitar-sistema necesita root (sudo)." >&2; exit 1; }
    systemctl disable --now laplace.target laplace-backend.service laplace-pwa.service laplace-agente.service laplace-backup.timer 2>/dev/null || true
    for u in "${UNIDADES[@]}"; do rm -f "/etc/systemd/system/$u"; done
    rm -f /etc/logrotate.d/laplace
    systemctl daemon-reload; echo "Unidades del sistema quitadas (el usuario laplace y /etc/laplace se conservan)." ;;
esac
