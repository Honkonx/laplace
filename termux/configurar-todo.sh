#!/data/data/com.termux/files/usr/bin/bash
# configurar-todo.sh — prepara .env/DB, configura APIs/IA/Telegram y crea admin.
#
# Uso:
#   ./termux/configurar-todo.sh [nativo|proot|udocker] [opciones]
#
# Opciones:
#   --sin-asistente       no abre la configuración ni crea administrador
#   --sin-configurar      no abre la configuración interactiva
#   --sin-admin           no crea el administrador web
#   --sin-verificar       no ejecuta la verificación final
#   --admin-usuario N     usuario administrador (por defecto: laplace-admin)
#   --telegram            prueba los tokens de Telegram con getMe
#   --json                salida JSON de la verificación
#   --sin-agente          no exige el agente en la verificación
#   -h, --help            muestra esta ayuda
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=comun.sh
source "$DIR/comun.sh"

MODO=""
SIN_CONFIGURAR=0
SIN_ADMIN=0

while [ $# -gt 0 ]; do
  case "$1" in
    nativo|native|termux) MODO="nativo" ;;
    proot|proot-distro|distro) MODO="proot" ;;
    udocker|docker|contenedor) MODO="udocker" ;;
    --sin-asistente) SIN_CONFIGURAR=1; SIN_ADMIN=1 ;;
    --sin-configurar|--sin-interactivo) SIN_CONFIGURAR=1 ;;
    --sin-admin) SIN_ADMIN=1 ;;
    --sin-verificar) SIN_VERIFICAR=1 ;;
    --admin-usuario)
      [ $# -ge 2 ] || fallo "Falta el valor de --admin-usuario."
      ADMIN_USUARIO="$2"; shift ;;
    --admin-usuario=*) ADMIN_USUARIO="${1#*=}" ;;
    --telegram) VERIFICAR_TELEGRAM=1 ;;
    --json) VERIFICAR_JSON=1 ;;
    --sin-agente) SIN_AGENTE=1 ;;
    --config) VERIFICAR_CONFIG=1 ;;
    --servicios) VERIFICAR_SERVICIOS=1 ;;
    -h|--help) uso "$0"; exit 0 ;;
    --) shift; break ;;
    -*) fallo "Opción desconocida: $1 (usa --help)" ;;
    *) fallo "Argumento desconocido: $1 (usa --help)" ;;
  esac
  shift
done
[ $# -eq 0 ] || fallo "Argumento desconocido: $1 (usa --help)"

if [ -z "$MODO" ]; then
  MODO="$(modo_desde_runtime)"
fi
case "$MODO" in
  nativo|proot|udocker) ;;
  *) fallo "Entorno desconocido: $MODO (usa nativo, proot o udocker)." ;;
esac

if [ "$SIN_VERIFICAR" = 0 ]; then
  VERIFICAR_CONFIG=1
fi
construir_flags
preparar_runtime "$MODO"

paso "Configuración completa de Laplace ($MODO)"
bash "$DIR/$MODO.sh" migrar

if [ "$SIN_CONFIGURAR" = 0 ]; then
  paso "Configuración de APIs, IA y Telegram"
  bash "$DIR/$MODO.sh" configurar
else
  aviso "configuración interactiva omitida"
fi

if [ "$SIN_ADMIN" = 0 ]; then
  paso "Administrador web"
  bash "$DIR/$MODO.sh" admin --admin-usuario "$ADMIN_USUARIO"
else
  aviso "creación de administrador omitida"
fi

if [ "$SIN_VERIFICAR" = 0 ]; then
  paso "Verificación"
  bash "$DIR/$MODO.sh" verificar "${VERIFICAR_FLAGS[@]}"
else
  aviso "verificación omitida"
fi

printf '\n%sConfiguración completada.%s\n' "$V" "$N"
echo "  arrancar: ./termux/iniciar-todo.sh $MODO"
echo "  estado:   ./termux/$MODO.sh estado"
