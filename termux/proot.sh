#!/data/data/com.termux/files/usr/bin/bash
# proot.sh — instala y controla Laplace dentro de proot-distro.
#
# Uso:
#   ./termux/proot.sh [instalar|iniciar|detener|estado|configurar|admin|logs|doctor|migrar|verificar|cloudflare] [opciones]
#
# Acciones:
#   instalar     crea/actualiza runtime-proot dentro del distro
#   iniciar      enciende backend y agente y mantiene la sesión abierta
#   detener      apaga los servicios
#   estado       muestra el estado
#   configurar   abre la configuración de APIs/proveedores
#   admin        crea el administrador web si no hay ninguno
#   logs         muestra los logs
#   doctor       ejecuta el diagnóstico
#   migrar       prepara .env y aplica las migraciones
#   verificar    comprueba configuración y servicios
#   cloudflare   controla el túnel Cloudflare (corre nativo en Termux, igual en los tres modos)
#
# Opciones:
#   --distro NOMBRE  distro de proot-distro (por defecto: debian)
#   --sin-asistente  --rehacer  --con-node  --con-ml  --con-pruebas
#   --configurar  --reconfigurar  --crear-admin  --admin-usuario N
#   --con-web        compila la web y la PWA si faltan
#   --lan  --sin-agente
#
# Ejemplos:
#   ./termux/proot.sh instalar --sin-asistente
#   ./termux/proot.sh iniciar
#   ./termux/proot.sh estado
#   ./termux/proot.sh cloudflare estado
#
set -euo pipefail

SCRIPT_USO="${BASH_SOURCE[0]}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$DIR/comun.sh"

case "${1:-}" in
  cloudflare|tunel|tunnel)
    shift
    exec bash "$DIR/cloudflare.sh" "$@"
    ;;
esac

MODO="proot"

if [ $# -gt 0 ]; then
  case "$1" in
    instalar|iniciar|detener|estado|configurar|admin|logs|doctor|migrar|verificar)
      fijar_accion "$1"; shift ;;
  esac
fi
parsear_flags "$@"
[ -n "$ACCION" ] || ACCION="instalar"

proot_disponible() {
  if ! command -v proot-distro >/dev/null 2>&1; then
    command -v pkg >/dev/null 2>&1 || fallo "No encuentro proot-distro. Instálalo con: pkg install proot-distro"
    paso "Instalando proot-distro"
    pkg install -y proot-distro || fallo "No se pudo instalar proot-distro."
  fi
}

proot_instalada() {
  local salida
  salida="$(proot-distro list 2>&1 || true)"
  printf '%s\n' "$salida" | grep -E "^[[:space:]]*\*[[:space:]]*$DISTRO[[:space:]]*$" >/dev/null
}

proot_ejecutar() {
  local cmd="$1"; shift
  proot-distro login "$DISTRO" --bind "$RAIZ:$RAIZ" -- bash -lc "$cmd" bash "$RAIZ" "$@"
}

proot_configurar() {
  proot_ejecutar 'cd "$1" && shift && bash ./configurar.sh "$@"'
}

proot_admin() {
  proot_ejecutar 'cd "$1" && shift && runtime/venv/bin/python backend/scripts/create_admin.py "$@"' \
    --username "$ADMIN_USUARIO" --si-no-hay
}

proot_requiere_instalado() {
  proot_disponible
  proot_instalada || fallo "El distro '$DISTRO' no está instalado. Ejecuta: ./termux/proot.sh instalar --sin-asistente"
  [ -f "$RAIZ/runtime/venv/pyvenv.cfg" ] || fallo "Laplace no está instalado en runtime-proot. Ejecuta: ./termux/proot.sh instalar --sin-asistente"
}

proot_estado() {
  proot_ejecutar 'cd "$1" && shift && bash ./laplace.sh estado'
}

proot_detener() {
  proot_ejecutar 'cd "$1" && shift && bash ./laplace.sh detener'
}

proot_iniciar() {
  local verif="${VERIFICAR_FLAGS[*]:-}"
  local comprobar=""
  if [ "$SIN_VERIFICAR" = 0 ]; then
    comprobar="&& { runtime/venv/bin/python ./termux/verificar-comun.py --servicios $verif || true; }"
  fi
  printf '\nMantén esta terminal abierta; Ctrl+C cierra la sesión (y los servicios).\n'
  proot_ejecutar "cd \"\$1\" && shift && bash ./laplace.sh iniciar \"\$@\" $comprobar && exec tail -f /dev/null" "${INICIAR_FLAGS[@]}"
}

proot_logs() {
  proot_ejecutar 'cd "$1" && shift && bash ./laplace.sh logs'
}

proot_doctor() {
  proot_ejecutar 'cd "$1" && shift && bash ./laplace.sh doctor'
}

proot_migrar() {
  paso "Preparando .env y base de datos"
  proot_ejecutar 'cd "$1" && shift && runtime/venv/bin/python install/comun/configurar_env.py && runtime/venv/bin/python -m alembic -c backend/api/alembic.ini upgrade head' \
    || fallo "Falló la preparación del .env o la migración dentro de proot."
  ok "base de datos y .env al día"
}

proot_verificar() {
  local verif="${VERIFICAR_FLAGS[*]:-}"
  proot_ejecutar "cd \"\$1\" && shift && runtime/venv/bin/python ./termux/verificar-comun.py $verif"
}

proot_instalar() {
  proot_disponible
  if ! proot_instalada; then
    paso "Instalando $DISTRO con proot-distro"
    proot-distro install "$DISTRO" || fallo "No se pudo instalar $DISTRO."
  fi
  ok "distro: $DISTRO"

  paso "Comprobando herramientas dentro de $DISTRO"
  proot_ejecutar 'faltan=""; for c in curl tar gzip sha256sum find awk; do command -v "$c" >/dev/null 2>&1 || faltan="$faltan $c"; done; if [ -n "$faltan" ]; then echo "Instalando:$faltan"; if command -v apt-get >/dev/null 2>&1; then export DEBIAN_FRONTEND=noninteractive; apt-get update && apt-get install -y --no-install-recommends curl ca-certificates tar gzip coreutils findutils gawk; else echo "AVISO: instala manualmente:$faltan"; fi; fi' \
    || aviso "No se pudieron comprobar/instalar las herramientas; el instalador avisará si falta algo."

  paso "Instalador Linux dentro de $DISTRO"
  proot_ejecutar 'cd "$1" && shift && export UV_LINK_MODE=copy && bash ./instalar.sh "$@"' "${INSTALL_FLAGS[@]}" \
    || fallo "Falló la instalación dentro de proot."

  if [ "$CONFIGURAR" = 1 ]; then
    paso "Conexiones (APIs de datos, IA y Telegram)"
    proot_configurar || true
  fi
  if [ "$CREAR_ADMIN" = 1 ]; then
    paso "Administrador de la web"
    proot_admin || true
  fi
}

case "$ACCION" in
  instalar)
    preparar_runtime proot
    proot_instalar
    mensaje_final proot
    ;;
  iniciar|detener|estado|configurar|admin|logs|doctor|migrar|verificar)
    preparar_runtime proot
    proot_requiere_instalado
    case "$ACCION" in
      iniciar)    proot_iniciar ;;
      detener)    proot_detener ;;
      estado)     proot_estado ;;
      configurar) proot_configurar ;;
      admin)      proot_admin ;;
      logs)       proot_logs ;;
      doctor)     proot_doctor ;;
      migrar)     proot_migrar ;;
      verificar)  proot_verificar ;;
    esac
    ;;
  *) fallo "Acción desconocida: $ACCION" ;;
esac
