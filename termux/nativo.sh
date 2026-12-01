#!/data/data/com.termux/files/usr/bin/bash
# nativo.sh — instala y controla Laplace en Termux nativo (sin contenedores).
#
# Uso:
#   ./termux/nativo.sh [instalar|iniciar|detener|estado|configurar|admin|logs|doctor|migrar|verificar|cloudflare] [opciones]
#
# Acciones:
#   instalar     crea/actualiza runtime-nativo, dependencias, .env y base de datos
#   iniciar      enciende backend y agente (o solo backend con --sin-agente)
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
# Opciones de instalación:
#   --sin-asistente  --rehacer  --con-node  --con-web  --con-ml  --con-pruebas
#   --configurar  --reconfigurar  --crear-admin  --admin-usuario N
#
# Opciones de arranque:
#   --lan  --sin-agente
#
# Ejemplos:
#   ./termux/nativo.sh instalar --sin-asistente
#   ./termux/nativo.sh iniciar --sin-agente
#   ./termux/nativo.sh estado
#   ./termux/nativo.sh cloudflare estado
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

MODO="nativo"

if [ $# -gt 0 ]; then
  case "$1" in
    instalar|iniciar|detener|estado|configurar|admin|logs|doctor|migrar|verificar)
      fijar_accion "$1"; shift ;;
  esac
fi
parsear_flags "$@"
[ -n "$ACCION" ] || ACCION="instalar"

nativo_python_glibc() {
  local candidato=""
  for candidato in "$PREFIX/glibc/bin/python3.12" "$PREFIX/glibc/bin/python3"; do
    [ -x "$candidato" ] || continue
    if env -u LD_LIBRARY_PATH "$candidato" -c 'import ssl, sqlite3' >/dev/null 2>&1; then
      printf '%s\n' "$candidato"
      return 0
    fi
  done
  return 1
}

asegurar_glibc() {
  if PYGLIBC="$(nativo_python_glibc)"; then
    ok "Python glibc: $("$PYGLIBC" --version 2>&1)"
    return
  fi
  command -v pkg >/dev/null 2>&1 || fallo "No encuentro pkg. Este modo es para Termux."
  paso "Instalando python-glibc y libsqlite-glibc"
  pkg install -y python-glibc libsqlite-glibc || fallo "No se pudo instalar python-glibc/libsqlite-glibc."
  PYGLIBC="$(nativo_python_glibc)" || fallo "python-glibc no importa ssl/sqlite3. Revisa la instalación."
  ok "Python glibc: $("$PYGLIBC" --version 2>&1)"
}

nativo_venv() {
  VENV="$RT/venv"
  if [ "$REHACER" = 1 ] && [ -d "$VENV" ]; then
    rm -rf "$VENV"
    ok "entorno anterior eliminado"
  fi
  if [ -f "$VENV/pyvenv.cfg" ] && ! grep -qF "home = $PREFIX/glibc/bin" "$VENV/pyvenv.cfg"; then
    rm -rf "$VENV"
    aviso "entorno de otro modo eliminado"
  fi
  if [ ! -x "$VENV/bin/python" ]; then
    env -u LD_LIBRARY_PATH "$PYGLIBC" -m venv "$VENV" || fallo "No se pudo crear el entorno Python."
  fi
  local enlace="" real="" base="" base_elegida=""
  for enlace in "$VENV"/bin/python3.*; do
    [ -e "$enlace" ] || continue
    base="$(basename "$enlace")"
    case "$base" in
      python3.[0-9]*) case "$base" in *-*) continue ;; esac ;;
      *) continue ;;
    esac
    [ -L "$enlace" ] || continue
    real="$(readlink -f "$enlace")"
    [ -n "$real" ] || continue
    rm -f "$enlace"
    cat > "$enlace" <<EOF
#!$PREFIX/bin/bash
unset LD_LIBRARY_PATH
exec -a "\$0" "$real" "\$@"
EOF
    chmod 700 "$enlace"
    base_elegida="$base"
    break
  done
  if [ -n "$base_elegida" ]; then
    ln -sfn "$base_elegida" "$VENV/bin/python3"
  elif [ ! -e "$VENV/bin/python3" ]; then
    ln -sfn python3.12 "$VENV/bin/python3"
  fi
  ln -sfn python3 "$VENV/bin/python"
  if ! "$VENV/bin/python" -c 'import sys, ssl, sqlite3' >/dev/null 2>&1; then
    fallo "El Python del entorno no funciona (revisa python-glibc/libsqlite-glibc)."
  fi
  ok "entorno: $VENV ($("$VENV/bin/python" --version 2>&1))"
}

nativo_configurar() {
  ( cd "$RAIZ" && bash ./configurar.sh )
}

nativo_admin() {
  ( cd "$RAIZ" && "$VENV/bin/python" backend/scripts/create_admin.py --username "$ADMIN_USUARIO" --si-no-hay )
}

nativo_requiere_instalado() {
  VENV="$RT/venv"
  [ -x "$RAIZ/runtime/venv/bin/python" ] || fallo "Laplace no está instalado en runtime-nativo. Ejecuta: ./termux/nativo.sh instalar --sin-asistente"
}

nativo_laplace() {
  ( cd "$RAIZ" && bash ./laplace.sh "$@" )
}

nativo_estado()  { nativo_laplace estado; }
nativo_detener() { nativo_laplace detener; }

nativo_iniciar() {
  nativo_laplace iniciar "${INICIAR_FLAGS[@]}"
  local codigo=$?
  if [ "$codigo" -eq 0 ] && [ "$SIN_VERIFICAR" = 0 ]; then
    "$VENV/bin/python" "$TERMUX_DIR/verificar-comun.py" --servicios "${VERIFICAR_FLAGS[@]}" || true
  fi
  return "$codigo"
}

nativo_logs()    { nativo_laplace logs; }
nativo_doctor()  { nativo_laplace doctor; }

nativo_migrar() {
  paso "Preparando .env y base de datos"
  ( cd "$RAIZ" && "$VENV/bin/python" install/comun/configurar_env.py ) || fallo "No se pudo preparar el .env."
  ( cd "$RAIZ" && "$VENV/bin/python" -m alembic -c backend/api/alembic.ini upgrade head ) \
    || fallo "Falló la migración de la base de datos."
  ok "base de datos y .env al día"
}

nativo_verificar() {
  ( cd "$RAIZ" && "$VENV/bin/python" "$TERMUX_DIR/verificar-comun.py" "${VERIFICAR_FLAGS[@]}" )
}

nativo_instalar() {
  paso "Revisando Termux"
  command -v pkg >/dev/null 2>&1 || fallo "No encuentro pkg. Este modo es para Termux."
  asegurar_glibc
  nativo_venv

  paso "Dependencias de Python"
  local reqs=(-r backend/requirements.txt)
  if [ "$CON_ML" = 1 ]; then reqs+=(-r backend/requirements-ml.txt); fi
  if [ "$CON_PRUEBAS" = 1 ]; then reqs+=(-r backend/requirements-dev.txt); fi
  ( cd "$RAIZ" && "$VENV/bin/python" -m pip install --disable-pip-version-check --no-input "${reqs[@]}" ) \
    || fallo "Falló la instalación de dependencias."
  ok "dependencias instaladas"

  if [ "$CON_NODE" = 1 ] || [ "$CON_WEB" = 1 ]; then
    paso "Node/pnpm, web y PWA"
    if ! command -v node >/dev/null 2>&1; then
      pkg install -y nodejs || fallo "No se pudo instalar nodejs."
    fi
    local node_bin pnpm_js
    node_bin="$(command -v node)"
    pnpm_js="$PREFIX/lib/node_modules/corepack/dist/pnpm.js"
    [ -f "$pnpm_js" ] || fallo "No encuentro corepack/pnpm. Instala nodejs con corepack."
    if [ -f "$RAIZ/frontend/package.json" ]; then
      if [ "$CON_NODE" = 1 ] || [ ! -f "$RAIZ/frontend/dist/index.html" ]; then
        ( cd "$RAIZ/frontend" && COREPACK_ENABLE_DOWNLOAD_PROMPT=0 "$node_bin" "$pnpm_js" install --frozen-lockfile ) \
          || fallo "Falló pnpm install en frontend/."
        ( cd "$RAIZ/frontend" && COREPACK_ENABLE_DOWNLOAD_PROMPT=0 "$node_bin" "$pnpm_js" build ) \
          || fallo "Falló la compilación de la web."
        ok "web compilada en frontend/dist"
      else
        ok "frontend/dist ya está compilada"
      fi
    else
      aviso "No existe frontend/package.json; se omite la web."
    fi
    if [ -f "$RAIZ/pwa/package.json" ]; then
      if [ "$CON_NODE" = 1 ] || [ ! -f "$RAIZ/pwa/dist/index.html" ]; then
        ( cd "$RAIZ/pwa" && COREPACK_ENABLE_DOWNLOAD_PROMPT=0 "$node_bin" "$pnpm_js" install --frozen-lockfile ) \
          || fallo "Falló pnpm install en pwa/."
        ( cd "$RAIZ/pwa" && COREPACK_ENABLE_DOWNLOAD_PROMPT=0 "$node_bin" "$pnpm_js" build ) \
          || fallo "Falló la compilación de la PWA."
        ok "PWA compilada en pwa/dist"
      else
        ok "pwa/dist ya está compilada"
      fi
    else
      aviso "No existe pwa/package.json; se omite la PWA."
    fi
  else
    paso "Web y PWA"
    if [ -f "$RAIZ/frontend/dist/index.html" ] && [ -f "$RAIZ/pwa/dist/index.html" ]; then
      ok "frontend/dist y pwa/dist ya están compiladas (no hace falta Node)"
    else
      aviso "La web y la PWA no se compilan: usa --con-web (o --con-node para recompilar)."
    fi
  fi

  paso "Configuración (.env)"
  ( cd "$RAIZ" && "$VENV/bin/python" install/comun/configurar_env.py ) || fallo "No se pudo preparar el .env."

  paso "Base de datos"
  ( cd "$RAIZ" && "$VENV/bin/python" -m alembic -c backend/api/alembic.ini upgrade head ) \
    || fallo "Falló la creación de la base de datos."
  ok "base de datos al día"

  if [ "$CON_ML" = 1 ] && ! grep -q '^LAPLACE_PYTHON_ML=' "$RAIZ/.env"; then
    printf '\nLAPLACE_PYTHON_ML=%s\n' "$VENV/bin/python" >> "$RAIZ/.env"
    ok "el reajuste semanal del modelo usará este Python (LAPLACE_PYTHON_ML)"
  fi

  paso "Diagnóstico"
  ( cd "$RAIZ" && "$VENV/bin/python" backend/scripts/doctor.py ) || true

  if [ "$CONFIGURAR" = 1 ]; then
    paso "Conexiones (APIs de datos, IA y Telegram)"
    nativo_configurar || true
  elif [ "$SIN_ASISTENTE" != 1 ] && [ -t 0 ] && [ -t 1 ]; then
    local respuesta="s"
    read -r -p "¿Configurar ahora tus conexiones? Detecta y prueba cada API [S/n] " respuesta || respuesta=n
    case "$respuesta" in
      n|N|no|NO) ;;
      *) nativo_configurar || true ;;
    esac
  fi

  if [ "$CREAR_ADMIN" = 1 ]; then
    paso "Administrador de la web"
    nativo_admin || true
  elif [ "$SIN_ASISTENTE" != 1 ] && [ -t 0 ] && [ -t 1 ]; then
    local respuesta="s"
    read -r -p "¿Crear tu administrador de la web? [S/n] " respuesta || respuesta=n
    case "$respuesta" in
      n|N|no|NO) ;;
      *) nativo_admin || true ;;
    esac
  fi
}

case "$ACCION" in
  instalar)
    preparar_runtime nativo
    nativo_instalar
    mensaje_final nativo
    ;;
  iniciar|detener|estado|configurar|admin|logs|doctor|migrar|verificar)
    preparar_runtime nativo
    nativo_requiere_instalado
    case "$ACCION" in
      iniciar)    nativo_iniciar ;;
      detener)    nativo_detener ;;
      estado)     nativo_estado ;;
      configurar) nativo_configurar ;;
      admin)      nativo_admin ;;
      logs)       nativo_logs ;;
      doctor)     nativo_doctor ;;
      migrar)     nativo_migrar ;;
      verificar)  nativo_verificar ;;
    esac
    ;;
  *) fallo "Acción desconocida: $ACCION" ;;
esac
