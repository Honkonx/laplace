#!/usr/bin/env bash
# Instalador de Laplace para Linux/macOS/WSL. Detalle y opciones: ./instalar.sh --help
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)   # Git Bash en Windows: el instalador de Windows es instalar.bat; se le pasan las mismas opciones con su sintaxis
    argumentos=()
    for a in "$@"; do
      case "$a" in
        --sin-asistente) argumentos+=(-SinAsistente) ;;
        --reconfigurar) argumentos+=(-Reconfigurar) ;;
        --con-web) argumentos+=(-ConWeb) ;;
        --con-node) argumentos+=(-ConNode) ;;
        --con-ml) argumentos+=(-ConML) ;;
        --con-pruebas) argumentos+=(-ConPruebas) ;;
        --rehacer) argumentos+=(-Rehacer) ;;
        *) argumentos+=("$a") ;;
      esac
    done
    echo "Git Bash en Windows: se usa instalar.bat"
    "$RAIZ/instalar.bat" "${argumentos[@]}"
    exit $? ;;
esac
exec bash "$RAIZ/install/linux/instalar.sh" "$@"
