#!/data/data/com.termux/files/usr/bin/bash
# preparar-entorno.sh — detecta y prepara el entorno de Termux para Laplace.
#
# Uso:
#   ./termux/preparar-entorno.sh [detectar|instalar] [opciones]
#
# Acciones:
#   detectar   muestra qué hay y qué falta; no cambia nada (por defecto)
#   instalar   instala lo que falte para el modo elegido
#
# Opciones:
#   --modo auto|nativo|proot|udocker|todos   modo a preparar (por defecto: auto)
#   --glibc            añade el repositorio termux-glibc si falta (necesario para nativo)
#   --con-web          compila la web y la PWA si faltan (requiere Node)
#   --con-node         recompila siempre la web y la PWA (desarrollo)
#   --con-udocker      instala udocker además del modo elegido
#   --proyecto         después del entorno ejecuta termux/<modo>.sh instalar --sin-asistente
#   --configurar       después del proyecto abre termux/configurar-todo.sh <modo>
#   --actualizar       ejecuta pkg update antes de instalar
#   --dry-run          muestra las órdenes sin ejecutarlas
#   --forzar           continúa aunque la arquitectura o el espacio no sean los esperados
#   -h, --help         muestra esta ayuda
#
# No modifica backend/, frontend/, install/ ni los demás scripts de termux/.
# No descarga el proyecto: supone que ya está copiado en el almacenamiento.
#
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=comun.sh
source "$DIR/comun.sh"

ACCION_ENTORNO="detectar"
case "${1:-}" in
  detectar|instalar|preparar)
    ACCION_ENTORNO="$1"
    [ "$ACCION_ENTORNO" = preparar ] && ACCION_ENTORNO="instalar"
    shift
    ;;
esac

MODO="auto"
GLIBC_REPO=0
CON_UDOCKER=0
CON_PROYECTO=0
CON_WEB=0
CON_NODE=0
CONFIGURAR=0
ACTUALIZAR=0
DRY_RUN=0
FORZAR=0

while [ $# -gt 0 ]; do
  case "$1" in
    --modo)
      [ $# -ge 2 ] || fallo "Falta el valor de --modo."
      MODO="$2"; shift ;;
    --modo=*) MODO="${1#*=}" ;;
    --glibc) GLIBC_REPO=1 ;;
    --con-udocker) CON_UDOCKER=1 ;;
    --con-web) CON_WEB=1 ;;
    --con-node) CON_NODE=1 ;;
    --proyecto) CON_PROYECTO=1 ;;
    --configurar) CONFIGURAR=1 ;;
    --actualizar) ACTUALIZAR=1 ;;
    --dry-run) DRY_RUN=1 ;;
    --forzar) FORZAR=1 ;;
    -h|--help) uso "$0"; exit 0 ;;
    --) shift; break ;;
    -*) fallo "Opción desconocida: $1 (usa --help)" ;;
    *) fallo "Argumento desconocido: $1 (usa --help)" ;;
  esac
  shift
done
[ $# -eq 0 ] || fallo "Argumento desconocido: $1 (usa --help)"

case "$MODO" in
  auto|nativo|proot|udocker|todos) ;;
  *) fallo "Modo desconocido: $MODO (usa auto, nativo, proot, udocker o todos)." ;;
esac
if [ "$MODO" = "todos" ] && { [ "$CON_PROYECTO" = 1 ] || [ "$CONFIGURAR" = 1 ]; }; then
  fallo "--proyecto/--configurar necesitan un modo concreto, no 'todos'."
fi

ejecutar() {
  if [ "$DRY_RUN" = 1 ]; then
    printf '    [dry-run] %s\n' "$*"
  else
    "$@"
  fi
}

tiene_cmd() { command -v "$1" >/dev/null 2>&1; }
tiene_pkg() { dpkg -s "$1" >/dev/null 2>&1; }

repo_glibc() {
  [ -f "$PREFIX/etc/apt/sources.list.d/glibc.list" ] \
    && grep -Eq '^[[:space:]]*deb[[:space:]].*termux-glibc' "$PREFIX/etc/apt/sources.list.d/glibc.list" 2>/dev/null
}

python_glibc() {
  local candidato
  for candidato in "$PREFIX/glibc/bin/python3.12" "$PREFIX/glibc/bin/python3"; do
    [ -x "$candidato" ] || continue
    if env -u LD_LIBRARY_PATH "$candidato" -c 'import ssl, sqlite3' >/dev/null 2>&1; then
      printf '%s\n' "$candidato"
      return 0
    fi
  done
  return 1
}

nativo_listo() { repo_glibc && python_glibc >/dev/null 2>&1; }
proot_listo() { tiene_cmd proot-distro; }
udocker_listo() { tiene_cmd udocker; }

recomendar() {
  if nativo_listo; then
    printf 'nativo\n'
  elif proot_listo; then
    printf 'proot\n'
  elif udocker_listo; then
    printf 'udocker\n'
  else
    printf 'proot\n'
  fi
}

espacio_libre_mb() {
  df -Pk "$RAIZ" 2>/dev/null | awk 'NR == 2 { print int($4 / 1024) }'
}

es_termux() {
  [ -n "${PREFIX:-}" ] && [ -x "$PREFIX/bin/pkg" ] && [ -d "$PREFIX/etc/apt" ]
}

comprobar_base() {
  if ! es_termux; then
    fallo "No parece Termux: falta pkg o el prefijo esperado. Este script es para Termux Android."
  fi
  local arq
  arq="$(uname -m 2>/dev/null || true)"
  case "$arq" in
    aarch64|arm64) ;;
    *)
      if [ "$FORZAR" = 1 ]; then
        aviso "arquitectura '$arq' no probada; continúo por --forzar"
      else
        fallo "Arquitectura '$arq' no soportada/probada. Usa ARM64/aarch64 o pasa --forzar."
      fi
      ;;
  esac
  local libre
  libre="$(espacio_libre_mb)"
  if [ -n "$libre" ] && [ "$libre" -lt 2048 ]; then
    if [ "$FORZAR" = 1 ]; then
      aviso "quedan ${libre} MB libres; el instalador Linux pide 2 GB, continúo por --forzar"
    else
      fallo "Quedan ${libre} MB libres. Libera espacio (se recomiendan 2 GB mínimo; 3-6 GB para varios modos)."
    fi
  fi
}

mostrar_estado() {
  local recomendado libre
  recomendado="$(recomendar)"
  libre="$(espacio_libre_mb)"

  paso "Entorno detectado"
  printf '    %-24s %s\n' "Termux:" "$([ -n "${PREFIX:-}" ] && echo sí || echo no)"
  printf '    %-24s %s\n' "Arquitectura:" "$(uname -m 2>/dev/null || echo '?')"
  printf '    %-24s %s\n' "Proyecto:" "$([ -f "$RAIZ/backend/requirements.txt" ] && echo sí || echo NO)"
  printf '    %-24s %s\n' "Espacio libre:" "${libre:-?} MB"
  printf '    %-24s %s\n' "Repo termux-glibc:" "$(repo_glibc && echo sí || echo no)"
  printf '    %-24s %s\n' "python-glibc:" "$(python_glibc 2>/dev/null || echo no)"
  printf '    %-24s %s\n' "libsqlite-glibc:" "$(tiene_pkg libsqlite-glibc && echo sí || echo no)"
  printf '    %-24s %s\n' "proot-distro:" "$(proot_listo && echo sí || echo no)"
  printf '    %-24s %s\n' "udocker:" "$(udocker_listo && echo sí || echo no)"
  printf '    %-24s %s\n' "proot:" "$(tiene_cmd proot && echo sí || echo no)"
  printf '    %-24s %s\n' "curl/tar/gzip:" "$(tiene_cmd curl && tiene_cmd tar && tiene_cmd gzip && echo sí || echo no)"
  printf '    %-24s %s\n' "frontend/dist:" "$([ -f "$RAIZ/frontend/dist/index.html" ] && echo sí || echo no)"
  printf '    %-24s %s\n' "pwa/dist:" "$([ -f "$RAIZ/pwa/dist/index.html" ] && echo sí || echo no)"
  printf '    %-24s %s\n' "cloudflared:" "$(tiene_cmd cloudflared && echo sí || echo no)"
  printf '    %-24s %s\n' "modelo/:" "$([ -d "$RAIZ/modelo" ] && echo sí || echo no)"
  printf '    %-24s %s\n' "runtime:" "$(readlink "$RAIZ/runtime" 2>/dev/null || echo 'sin enlace')"
  printf '    %-24s %s\n' "Modo recomendado:" "$recomendado"

  if nativo_listo && proot_listo && udocker_listo; then
    ok "entorno completo: nativo, proot y udocker disponibles"
  elif nativo_listo; then
    ok "nativo listo (glibc + Python glibc)"
  elif proot_listo; then
    ok "proot listo; nativo necesitaría el repo glibc"
  elif udocker_listo; then
    ok "udocker listo; nativo necesitaría el repo glibc"
  else
    aviso "entorno mínimo: se puede preparar proot o nativo"
  fi
}

agregar_repo_glibc() {
  if repo_glibc; then
    ok "repositorio termux-glibc ya configurado"
    return
  fi
  local archivo="$PREFIX/etc/apt/sources.list.d/glibc.list"
  if [ "$DRY_RUN" = 1 ]; then
    printf '    [dry-run] añadir repo termux-glibc en %s\n' "$archivo"
    return
  fi
  mkdir -p "$(dirname "$archivo")"
  if [ -f "$archivo" ]; then
    printf '%s\n' 'deb https://packages-cf.termux.dev/apt/termux-glibc/ glibc stable' >> "$archivo"
  else
    printf '%s\n' 'deb https://packages-cf.termux.dev/apt/termux-glibc/ glibc stable' > "$archivo"
  fi
  ok "repositorio termux-glibc añadido"
}

pkg_instalar() {
  ejecutar pkg install -y "$@"
}

preparar_nativo() {
  paso "Preparando modo nativo"
  if ! repo_glibc; then
    if [ "$GLIBC_REPO" = 1 ]; then
      agregar_repo_glibc
      ejecutar pkg update
    else
      fallo "Falta el repositorio termux-glibc. En un Termux sin ese repositorio ejecuta: ./termux/preparar-entorno.sh instalar --modo nativo --glibc"
    fi
  fi
  pkg_instalar python-glibc libsqlite-glibc
  if [ "$DRY_RUN" = 0 ]; then
    nativo_listo || fallo "python-glibc/libsqlite-glibc no quedaron operativos. Revisa: pkg install python-glibc libsqlite-glibc"
    ok "nativo preparado"
  fi
}

preparar_proot() {
  paso "Preparando modo proot"
  pkg_instalar proot-distro
  if [ "$DRY_RUN" = 0 ]; then
    proot_listo || fallo "proot-distro no quedó instalado."
    ok "proot preparado (el distro Debian se descarga al ejecutar proot.sh instalar)"
  fi
}

preparar_udocker() {
  paso "Preparando modo udocker"
  pkg_instalar udocker
  if [ "$DRY_RUN" = 0 ]; then
    udocker_listo || fallo "udocker no quedó instalado."
    ok "udocker preparado"
  fi
}

preparar_base() {
  paso "Herramientas base"
  pkg_instalar curl tar gzip coreutils findutils gawk python
  if ! tiene_cmd cloudflared; then
    paso "Instalando cloudflared (opcional para Cloudflare Tunnel)"
    ejecutar pkg install -y cloudflared || aviso "No se pudo instalar cloudflared; Cloudflare quedará deshabilitado hasta instalarlo."
  fi
}

preparar_modo() {
  local modo="$1"
  case "$modo" in
    nativo) preparar_nativo ;;
    proot) preparar_proot ;;
    udocker) preparar_udocker ;;
    *) fallo "Modo interno desconocido: $modo" ;;
  esac
}

instalar_entorno() {
  comprobar_base
  local objetivo recomendado
  recomendado="$(recomendar)"
  if [ "$MODO" = "auto" ]; then
    if [ "$GLIBC_REPO" = 1 ] && ! nativo_listo; then
      objetivo="nativo"
    else
      objetivo="$recomendado"
    fi
  else
    objetivo="$MODO"
  fi

  if [ "$ACTUALIZAR" = 1 ]; then
    paso "Actualizando índices de pkg"
    ejecutar pkg update
  fi
  preparar_base

  case "$objetivo" in
    nativo)
      preparar_nativo ;;
    proot)
      preparar_proot ;;
    udocker)
      preparar_udocker ;;
    todos)
      if repo_glibc || [ "$GLIBC_REPO" = 1 ]; then
        preparar_nativo
      else
        aviso "nativo omitido: falta el repo glibc (usa --glibc para añadirlo)"
      fi
      preparar_proot
      preparar_udocker ;;
    *)
      fallo "Objetivo desconocido: $objetivo" ;;
  esac

  if [ "$CON_UDOCKER" = 1 ] && [ "$objetivo" != "udocker" ] && [ "$objetivo" != "todos" ]; then
    preparar_udocker
  fi

  if [ "$CON_PROYECTO" = 1 ]; then
    local proyecto_modo="$objetivo"
    [ "$proyecto_modo" = "todos" ] && fallo "No puedo instalar el proyecto para 'todos'; elige un modo."
    [ "$proyecto_modo" = "auto" ] && proyecto_modo="$recomendado"
    if [ ! -f "$RAIZ/backend/requirements.txt" ]; then
      fallo "No encuentro el proyecto en $RAIZ. Cópialo antes de usar --proyecto."
    fi
    paso "Instalando el proyecto en modo $proyecto_modo"
    local flags_proyecto=(--sin-asistente)
    [ "$CON_WEB" = 1 ] && flags_proyecto+=(--con-web)
    [ "$CON_NODE" = 1 ] && flags_proyecto+=(--con-node)
    ejecutar bash "$DIR/$proyecto_modo.sh" instalar "${flags_proyecto[@]}"
    if [ "$CONFIGURAR" = 1 ]; then
      paso "Configurando el proyecto en modo $proyecto_modo"
      ejecutar bash "$DIR/configurar-todo.sh" "$proyecto_modo"
    fi
  elif [ "$CONFIGURAR" = 1 ]; then
    local config_modo="$objetivo"
    [ "$config_modo" = "todos" ] && fallo "No puedo configurar 'todos'; elige un modo."
    [ "$config_modo" = "auto" ] && config_modo="$recomendado"
    paso "Configurando el proyecto en modo $config_modo"
    ejecutar bash "$DIR/configurar-todo.sh" "$config_modo"
  fi

  if [ "$DRY_RUN" = 0 ]; then
    echo
    mostrar_estado
    printf '\n%sEntorno preparado.%s\n' "$V" "$N"
    echo "  siguiente paso: ./termux/iniciar-todo.sh $objetivo"
    echo "  si faltan claves: ./termux/configurar-todo.sh $objetivo"
  fi
}

case "$ACCION_ENTORNO" in
  detectar)
    comprobar_base
    mostrar_estado
    ;;
  instalar)
    instalar_entorno
    ;;
  *)
    fallo "Acción desconocida: $ACCION_ENTORNO" ;;
esac
