#!/data/data/com.termux/files/usr/bin/bash
# udocker.sh — instala y controla Laplace dentro de udocker.
#
# Uso:
#   ./termux/udocker.sh [instalar|iniciar|detener|estado|configurar|admin|logs|doctor|migrar|verificar|cloudflare] [opciones]
#
# Acciones:
#   instalar     crea/actualiza runtime-udocker dentro del contenedor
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
#   --imagen IMAGEN       imagen udocker (por defecto: debian:bookworm-slim)
#   --contenedor NOMBRE   nombre del contenedor (por defecto: laplace)
#   --sin-asistente  --rehacer  --con-node  --con-ml  --con-pruebas
#   --configurar  --reconfigurar  --crear-admin  --admin-usuario N
#   --con-web        compila la web y la PWA si faltan
#   --lan  --sin-agente
#
# Ejemplos:
#   ./termux/udocker.sh instalar --sin-asistente
#   ./termux/udocker.sh iniciar
#   ./termux/udocker.sh estado
#   ./termux/udocker.sh cloudflare estado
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

MODO="udocker"

if [ $# -gt 0 ]; then
  case "$1" in
    instalar|iniciar|detener|estado|configurar|admin|logs|doctor|migrar|verificar)
      fijar_accion "$1"; shift ;;
  esac
fi
parsear_flags "$@"
[ -n "$ACCION" ] || ACCION="instalar"

udocker_disponible() {
  command -v udocker >/dev/null 2>&1 || fallo "Falta udocker. Instálalo (p. ej. pip install udocker) y vuelve a ejecutar."
  command -v python3 >/dev/null 2>&1 || {
    command -v pkg >/dev/null 2>&1 || fallo "Falta python3."
    pkg install -y python || fallo "No se pudo instalar python."
  }
  [ -x "$PREFIX/bin/proot" ] || {
    command -v pkg >/dev/null 2>&1 || fallo "Falta proot."
    pkg install -y proot || fallo "No se pudo instalar proot."
  }
  [ -x "$PREFIX/bin/curl" ] || {
    command -v pkg >/dev/null 2>&1 || fallo "Falta curl."
    pkg install -y curl || fallo "No se pudo instalar curl."
  }
  [ -x "$PREFIX/bin/tar" ] || {
    command -v pkg >/dev/null 2>&1 || fallo "Falta tar."
    pkg install -y tar || fallo "No se pudo instalar tar."
  }
}

udocker_config() {
  UDOCKER_BIN="$RT/bin"
  UDOCKER_CONF="$RT/udocker.conf"
  mkdir -p "$UDOCKER_BIN"
  local py3
  py3="$(command -v python3)"
  cat > "$UDOCKER_BIN/tar" <<PY
#!$py3
import fnmatch, os, sys, tarfile
REAL = "$PREFIX/bin/tar"
args = sys.argv[1:]

def delegate():
    os.execv(REAL, [REAL] + args)

extract = False
for a in args:
    if a == "--extract" or a == "-x":
        extract = True
    elif a.startswith("-") and not a.startswith("--") and "x" in a[1:]:
        extract = True
if not extract:
    delegate()

dest = None
tarf = None
excludes = []
i = 0
while i < len(args):
    a = args[i]
    if a == "-C" and i + 1 < len(args):
        dest = args[i + 1]; i += 2; continue
    if a == "-f" and i + 1 < len(args):
        tarf = args[i + 1]; i += 2; continue
    if a.startswith("-C") and len(a) > 2:
        dest = a[2:]; i += 1; continue
    if a.startswith("-f") and len(a) > 2:
        tarf = a[2:]; i += 1; continue
    if a.startswith("-") and not a.startswith("--") and "f" in a[1:]:
        if i + 1 < len(args):
            tarf = args[i + 1]; i += 2; continue
    if a == "--exclude" and i + 1 < len(args):
        excludes.append(args[i + 1]); i += 2; continue
    if a.startswith("--exclude="):
        excludes.append(a.split("=", 1)[1]); i += 1; continue
    i += 1

if not dest or not tarf:
    delegate()

def excluded(name):
    name = name.lstrip("./")
    if name.startswith("dev/") or name.startswith("etc/udev/devices/"):
        return True
    for pat in excludes:
        if fnmatch.fnmatch(name, pat) or fnmatch.fnmatch("./" + name, pat):
            return True
    return False

try:
    with tarfile.open(tarf, "r:*") as t:
        members = [m for m in t.getmembers() if not excluded(m.name)]
        try:
            t.extractall(dest, members=members, filter="fully_trusted")
        except TypeError:
            t.extractall(dest, members=members)
except Exception as exc:
    sys.stderr.write("tar wrapper: %s\n" % exc)
    sys.exit(1)
PY
  chmod 700 "$UDOCKER_BIN/tar"
  cat > "$UDOCKER_CONF" <<EOF
[DEFAULT]
use_curl_executable = $PREFIX/bin/curl
root_path = $UDOCKER_BIN:$PREFIX/bin
use_proot_executable = $PREFIX/bin/proot
proot_noseccomp = True
proot_link2symlink = True
EOF
  ok "configuración udocker: $UDOCKER_CONF"
}

udocker_cid() {
  local salida
  salida="$("${UDOCKER[@]}" ps 2>/dev/null || true)"
  printf '%s\n' "$salida" | grep -F "['$CONTENEDOR']" | awk 'NR == 1 { print $1 }' || true
}

udocker_set_cmd() {
  local cmd="$1"
  python3 - "$UDOCKER_HOME" "$CID" "$cmd" <<'PY'
import json, pathlib, sys
home, cid, cmd = sys.argv[1], sys.argv[2], sys.argv[3]
ruta = pathlib.Path(home) / "containers" / cid / "container.json"
datos = json.loads(ruta.read_text())
cfg = datos.setdefault("config", {})
cfg["Cmd"] = ["/bin/bash", "-lc", cmd]
cfg["Entrypoint"] = None
ruta.write_text(json.dumps(datos))
PY
}

udocker_ejecutar() {
  local cmd="$1"
  local con_volumen="${2:-1}"
  udocker_set_cmd "$cmd"
  if [ "$con_volumen" = 1 ]; then
    "${UDOCKER[@]}" run --nobanner --volume="$RAIZ:/opt/laplace" --workdir=/opt/laplace "$CID"
  else
    "${UDOCKER[@]}" run --nobanner "$CID"
  fi
}

udocker_inicializar() {
  udocker_disponible
  udocker_config
  UDOCKER=(udocker --config="$UDOCKER_CONF")
  UDOCKER_HOME="$("${UDOCKER[@]}" showconf 2>/dev/null | sed -n 's/^homedir = //p' | sed -n '1p')"
  [ -n "$UDOCKER_HOME" ] || UDOCKER_HOME="$HOME/.udocker"
  CID="$(udocker_cid)"
}

udocker_requiere_instalado() {
  [ -n "$CID" ] || fallo "No existe el contenedor '$CONTENEDOR'. Ejecuta: ./termux/udocker.sh instalar --sin-asistente"
  [ -f "$RAIZ/runtime/venv/pyvenv.cfg" ] || fallo "Laplace no está instalado en runtime-udocker. Ejecuta: ./termux/udocker.sh instalar --sin-asistente"
}

udocker_preparar() {
  udocker_inicializar

  paso "Preparando imagen y contenedor"
  local imagenes
  imagenes="$("${UDOCKER[@]}" images 2>/dev/null || true)"
  if printf '%s\n' "$imagenes" | grep -F "$IMAGEN" >/dev/null; then
    ok "imagen ya descargada: $IMAGEN"
  else
    "${UDOCKER[@]}" pull "$IMAGEN" || fallo "No se pudo descargar la imagen $IMAGEN."
  fi

  if [ -n "$CID" ] && [ "$REHACER" = 1 ]; then
    "${UDOCKER[@]}" rm -f "$CID" >/dev/null 2>&1 || true
    CID=""
    ok "contenedor anterior eliminado"
  fi
  if [ -z "$CID" ]; then
    PATH="$UDOCKER_BIN:$PATH" "${UDOCKER[@]}" create --name="$CONTENEDOR" "$IMAGEN" \
      || fallo "No se pudo crear el contenedor (revisa el wrapper tar y la configuración udocker)."
    CID="$(udocker_cid)"
  fi
  [ -n "$CID" ] || fallo "No se pudo localizar el contenedor '$CONTENEDOR'."
  ok "contenedor: $CONTENEDOR ($CID)"

  paso "Herramientas dentro del contenedor"
  udocker_ejecutar 'if command -v curl >/dev/null 2>&1 && command -v tar >/dev/null 2>&1 && command -v gzip >/dev/null 2>&1 && command -v sha256sum >/dev/null 2>&1 && command -v find >/dev/null 2>&1 && command -v awk >/dev/null 2>&1; then echo "herramientas OK"; else if command -v apt-get >/dev/null 2>&1; then export DEBIAN_FRONTEND=noninteractive; apt-get update && apt-get install -y --no-install-recommends curl ca-certificates tar gzip coreutils findutils gawk; else echo "AVISO: la imagen no usa apt-get; instala curl tar gzip coreutils findutils gawk"; fi; fi' 0 \
    || fallo "No se pudieron preparar las herramientas dentro del contenedor."
}

udocker_instalar() {
  udocker_preparar
  paso "Instalador Linux dentro de udocker"
  udocker_ejecutar "cd /opt/laplace && export UV_LINK_MODE=copy && bash ./instalar.sh ${INSTALL_FLAGS[*]}" 1 \
    || fallo "Falló la instalación dentro de udocker."

  if [ "$CONFIGURAR" = 1 ]; then
    paso "Conexiones (APIs de datos, IA y Telegram)"
    udocker_ejecutar 'cd /opt/laplace && bash ./configurar.sh' 1 || true
  fi
  if [ "$CREAR_ADMIN" = 1 ]; then
    paso "Administrador de la web"
    local usuario_q
    usuario_q="$(printf '%q' "$ADMIN_USUARIO")"
    udocker_ejecutar "cd /opt/laplace && runtime/venv/bin/python backend/scripts/create_admin.py --username $usuario_q --si-no-hay" 1 || true
  fi
}

udocker_estado() {
  udocker_ejecutar 'cd /opt/laplace && bash ./laplace.sh estado' 1
}

udocker_detener() {
  udocker_ejecutar 'cd /opt/laplace && bash ./laplace.sh detener' 1
}

udocker_iniciar() {
  local flags="${INICIAR_FLAGS[*]:-}"
  local verif="${VERIFICAR_FLAGS[*]:-}"
  local comprobar=""
  if [ "$SIN_VERIFICAR" = 0 ]; then
    comprobar="&& { runtime/venv/bin/python ./termux/verificar-comun.py --servicios $verif || true; }"
  fi
  printf '\nMantén esta terminal abierta; Ctrl+C cierra la sesión (y los servicios).\n'
  udocker_ejecutar "cd /opt/laplace && bash ./laplace.sh iniciar $flags $comprobar && exec tail -f /dev/null" 1
}

udocker_configurar() {
  udocker_ejecutar 'cd /opt/laplace && bash ./configurar.sh' 1
}

udocker_admin() {
  local usuario_q
  usuario_q="$(printf '%q' "$ADMIN_USUARIO")"
  udocker_ejecutar "cd /opt/laplace && runtime/venv/bin/python backend/scripts/create_admin.py --username $usuario_q --si-no-hay" 1
}

udocker_logs() {
  udocker_ejecutar 'cd /opt/laplace && bash ./laplace.sh logs' 1
}

udocker_doctor() {
  udocker_ejecutar 'cd /opt/laplace && bash ./laplace.sh doctor' 1
}

udocker_migrar() {
  paso "Preparando .env y base de datos"
  udocker_ejecutar 'cd /opt/laplace && runtime/venv/bin/python install/comun/configurar_env.py && runtime/venv/bin/python -m alembic -c backend/api/alembic.ini upgrade head' 1 \
    || fallo "Falló la preparación del .env o la migración dentro de udocker."
  ok "base de datos y .env al día"
}

udocker_verificar() {
  local verif="${VERIFICAR_FLAGS[*]:-}"
  udocker_ejecutar "cd /opt/laplace && runtime/venv/bin/python ./termux/verificar-comun.py $verif" 1
}

case "$ACCION" in
  instalar)
    preparar_runtime udocker
    udocker_instalar
    mensaje_final udocker
    ;;
  iniciar|detener|estado|configurar|admin|logs|doctor|migrar|verificar)
    preparar_runtime udocker
    udocker_inicializar
    udocker_requiere_instalado
    case "$ACCION" in
      iniciar)    udocker_iniciar ;;
      detener)    udocker_detener ;;
      estado)     udocker_estado ;;
      configurar) udocker_configurar ;;
      admin)      udocker_admin ;;
      logs)       udocker_logs ;;
      doctor)     udocker_doctor ;;
      migrar)     udocker_migrar ;;
      verificar)  udocker_verificar ;;
    esac
    ;;
  *) fallo "Acción desconocida: $ACCION" ;;
esac
