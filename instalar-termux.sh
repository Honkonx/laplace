#!/data/data/com.termux/files/usr/bin/bash
# instalar-termux.sh — instala Laplace en Termux desde cero.
#
# Uso:
#   ./instalar-termux.sh [--modo auto|nativo|proot|udocker] [--con-web] [--glibc]
#                        [--configurar] [--actualizar] [--destino RUTA] [--repo URL]
#
# Si el script ya está dentro del proyecto, instala esa copia. Si se ejecuta suelto,
# clona el repositorio en $HOME/Laplace (o en --destino) y prepara el entorno.
#
set -euo pipefail

DESTINO="${LAPLACE_DESTINO:-$HOME/Laplace}"
REPO="${LAPLACE_REPO:-https://github.com/Honkonx/laplace.git}"
MODO="auto"
CON_WEB=0
GLIBC=0
CONFIGURAR=0
ACTUALIZAR=0
DESTINO_FIJADO=0

paso()  { printf '\n==> %s\n' "$1"; }
ok()    { printf '    [OK] %s\n' "$1"; }
aviso() { printf '    [AVISO] %s\n' "$1"; }
fallo() { printf '    [FALLO] %s\n' "$1" >&2; exit 1; }

uso() {
  sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --modo)
      [ $# -ge 2 ] || fallo "Falta el valor de --modo."
      MODO="$2"; shift ;;
    --modo=*) MODO="${1#*=}" ;;
    --con-web) CON_WEB=1 ;;
    --glibc) GLIBC=1 ;;
    --configurar) CONFIGURAR=1 ;;
    --actualizar) ACTUALIZAR=1 ;;
    --destino)
      [ $# -ge 2 ] || fallo "Falta el valor de --destino."
      DESTINO="$2"; DESTINO_FIJADO=1; shift ;;
    --destino=*) DESTINO="${1#*=}"; DESTINO_FIJADO=1 ;;
    --repo)
      [ $# -ge 2 ] || fallo "Falta el valor de --repo."
      REPO="$2"; shift ;;
    --repo=*) REPO="${1#*=}" ;;
    -h|--help) uso; exit 0 ;;
    --) shift; break ;;
    -*) fallo "Opción desconocida: $1 (usa --help)" ;;
    *) fallo "Argumento desconocido: $1 (usa --help)" ;;
  esac
  shift
done
[ $# -eq 0 ] || fallo "Argumento desconocido: $1 (usa --help)"

case "$MODO" in auto|nativo|proot|udocker) ;; *) fallo "Modo desconocido: $MODO (usa auto, nativo, proot o udocker)." ;; esac
case "$DESTINO" in "~") DESTINO="$HOME" ;; "~/"*) DESTINO="$HOME/${DESTINO#~/}" ;; esac

[ -n "${PREFIX:-}" ] && [ -x "$PREFIX/bin/pkg" ] || fallo "Esto es para Termux: no encuentro pkg."
command -v bash >/dev/null 2>&1 || fallo "Falta bash en Termux."
command -v git >/dev/null 2>&1 || {
  paso "Instalando git"
  pkg install -y git || fallo "No se pudo instalar git."
}

ORIGEN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROYECTO="$ORIGEN"
if [ "$DESTINO_FIJADO" = 1 ] || [ ! -f "$PROYECTO/backend/requirements.txt" ]; then
  PROYECTO="$DESTINO"
fi

paso "Proyecto"
if [ -f "$PROYECTO/backend/requirements.txt" ]; then
  ok "usando $PROYECTO"
  if [ "$ACTUALIZAR" = 1 ]; then
    [ -d "$PROYECTO/.git" ] || fallo "No puedo actualizar: $PROYECTO no es un repositorio git."
    git -C "$PROYECTO" pull --ff-only || fallo "No se pudo actualizar el repositorio."
    ok "repositorio actualizado"
  fi
else
  if [ -e "$PROYECTO" ] && [ -n "$(ls -A "$PROYECTO" 2>/dev/null || true)" ]; then
    fallo "$PROYECTO existe y no parece una copia de Laplace; usa --destino con una carpeta vacía."
  fi
  mkdir -p "$(dirname "$PROYECTO")"
  paso "Clonando $REPO en $PROYECTO"
  git clone "$REPO" "$PROYECTO" || fallo "No se pudo clonar el repositorio."
  ok "repositorio clonado"
fi

[ -f "$PROYECTO/backend/requirements.txt" ] || fallo "No encuentro backend/requirements.txt en $PROYECTO."
[ -f "$PROYECTO/termux/preparar-entorno.sh" ] || fallo "El repositorio no incluye termux/preparar-entorno.sh; actualiza o copia los scripts de termux/."

# Un repositorio publicado desde Windows puede traer los scripts sin el bit de ejecución: se les da aquí, y los scripts se llaman entre sí con `bash` de todos modos.
chmod +x "$PROYECTO"/termux/*.sh "$PROYECTO"/termux/verificar-comun.py "$PROYECTO"/instalar-termux.sh "$PROYECTO"/configurar-termux.sh "$PROYECTO"/iniciar-termux.sh 2>/dev/null || true

if [ "$CON_WEB" != 1 ] && { [ ! -f "$PROYECTO/frontend/dist/index.html" ] || [ ! -f "$PROYECTO/pwa/dist/index.html" ]; }; then
  aviso "El clon no trae web/PWA compiladas. Para generarlas, vuelve a ejecutar con --con-web; sin ellas solo funcionan API, bot y agente."
fi

argumentos=(instalar --modo "$MODO" --proyecto)
[ "$CON_WEB" = 1 ] && argumentos+=(--con-web)
[ "$GLIBC" = 1 ] && argumentos+=(--glibc)
[ "$CONFIGURAR" = 1 ] && argumentos+=(--configurar)
[ "$ACTUALIZAR" = 1 ] && argumentos+=(--actualizar)

paso "Preparando Termux y el proyecto ($MODO)"
( cd "$PROYECTO" && bash ./termux/preparar-entorno.sh "${argumentos[@]}" ) \
  || fallo "Falló la preparación del entorno."

printf '\nListo. Proyecto: %s\n' "$PROYECTO"
printf '  configurar: cd %q && ./configurar-termux.sh\n' "$PROYECTO"
printf '  encender:   cd %q && ./iniciar-termux.sh\n' "$PROYECTO"
printf '  Cloudflare: cd %q && ./termux/cloudflare.sh configurar   (opcional)\n' "$PROYECTO"
