"""Prepara el paquete de datos para llevar Laplace a otro aparato (por ejemplo un móvil con Termux): la base respaldada de forma consistente y los datos que el repositorio
público NO trae (histórico y artefactos del modelo, alias y conocimiento de equipos).

Uso (desde la raíz del repositorio, en la máquina de origen):
    python backend/scripts/preparar_paquete_movil.py --destino CARPETA [--sin-base] [--sin-datos]

Genera en CARPETA:
    bot_deportivo-AAAAMMDD-HHMMSS.db.gz (+ .sha256)   la base, por la API de respaldo en línea de SQLite (consistente aunque esté en uso), ya verificada contra el origen
    datos_del_modelo.tar.gz                           backend/data/datos, backend/api/ml/artefactos, los alias y el conocimiento de equipos (rutas relativas a la raíz)
    env.plantilla                                     SOLO los nombres de las variables del `.env` (sin valores) para que el otro aparato rellene las suyas
    MANIFIESTO.json                                   tamaños, huellas SHA-256 y commit
    LEEME.txt                                         cómo restaurarlo en el aparato de destino

Garantías: solo LEE la base de origen (no la modifica) y no abre ni copia el `.env` ni ninguna clave. Un token de Telegram no puede estar encendido en dos máquinas a la vez: el otro
aparato usa su propio bot. Mover datos entre entornos lo decide quien opera el sistema (database-safety.md): este script solo prepara la copia, no la aplica en ningún sitio."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import backup_laplace as bk  # noqa: E402

# Lo que el repositorio público no trae y el modelo necesita (rutas relativas a la raíz).
DATOS_DEL_MODELO = ("backend/data/datos", "backend/api/ml/artefactos", "backend/api/ml/alias", "backend/knowledge/sports")
EXCLUIDOS = ("__pycache__", ".pyc")
COLUMNAS_SENSIBLES = ("token", "secret", "password", "passwd", "api_key", "apikey", "clave")


def _sha(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def columnas_sensibles(base: Path) -> list[str]:
    """Nombres `tabla.columna` que suenan a secreto (solo los nombres, nunca valores): sirve para revisar antes de mover una base a otro aparato."""
    con = sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True)
    try:
        salida = []
        for (tabla,) in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall():
            for col in con.execute(f'pragma table_info("{tabla}")').fetchall():
                if any(p in col[1].lower() for p in COLUMNAS_SENSIBLES):
                    salida.append(f"{tabla}.{col[1]}")
        return sorted(salida)
    finally:
        con.close()


def empaquetar_datos(destino: Path) -> dict:
    tar = destino / "datos_del_modelo.tar.gz"
    n = 0
    with tarfile.open(tar, "w:gz") as t:
        for rel in DATOS_DEL_MODELO:
            origen = RAIZ / rel
            if not origen.exists():
                continue
            for archivo in sorted([origen] if origen.is_file() else origen.rglob("*")):
                if archivo.is_file() and not any(x in archivo.as_posix() for x in EXCLUIDOS):
                    t.add(archivo, arcname=archivo.relative_to(RAIZ).as_posix())
                    n += 1
    return {"archivo": tar.name, "archivos": n, "bytes": tar.stat().st_size, "sha256": _sha(tar)}


def plantilla_env(destino: Path) -> Path:
    """Los nombres de variable que el sistema reconoce, sin ningún valor (sale del registro de conexiones, no del `.env`)."""
    from backend.api.core import conexiones as cx

    nombres = sorted(cx.variables_declaradas())
    ruta = destino / "env.plantilla"
    ruta.write_text("# Variables que reconoce Laplace. Copia este archivo como .env en el aparato de destino y rellena SOLO las tuyas.\n"
                    "# El bot de Telegram del aparato de destino debe ser uno propio: un token no puede usarse en dos máquinas a la vez.\n"
                    + "\n".join(f"{n}=" for n in nombres) + "\n", encoding="utf-8")
    return ruta


def commit_actual() -> str:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, capture_output=True, text=True, check=False)
    return r.stdout.strip() or "desconocido"


LEEME = """Paquete de datos de Laplace — {fecha} UTC (commit {commit})

Qué trae
  {base}            la base de datos (SQLite comprimida) ya verificada contra el origen
  datos_del_modelo.tar.gz   histórico, artefactos del modelo, alias y conocimiento de equipos (lo que el repositorio público no trae)
  env.plantilla             nombres de las variables del .env, sin valores
  MANIFIESTO.json           tamaños y huellas SHA-256

Cómo restaurarlo en el aparato de destino (Termux), desde la raíz del proyecto ya instalado y SIN el sistema encendido:
  1. Comprueba las huellas:   sha256sum -c {base}.sha256
  2. Datos del modelo:        tar -xzf datos_del_modelo.tar.gz
  3. Base:                    gunzip -c {base} > backend/db/bot_deportivo.db      (hazlo con el sistema apagado; si ya había una base, guárdala antes)
  4. Configuración:           cp env.plantilla .env   y rellena tus claves (un bot de Telegram propio de ese aparato)
  5. Comprobación previa:     ./termux/prevuelo.sh
  6. Arranque y vigilante:    ./termux/iniciar.sh ; ./termux/vigilar.sh iniciar ; ./termux/instalar-arranque.sh instalar
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--destino", type=Path, required=True, help="carpeta donde dejar el paquete (se crea; se recomienda una ignorada por git, como .qa/)")
    ap.add_argument("--base", type=Path, help="base SQLite de origen (por defecto, la de DATABASE_URL)")
    ap.add_argument("--sin-base", action="store_true", help="no incluir la base (empezar con una vacía en el destino)")
    ap.add_argument("--sin-datos", action="store_true", help="no incluir los datos del modelo")
    args = ap.parse_args()
    destino: Path = args.destino
    destino.mkdir(parents=True, exist_ok=True)
    manifiesto: dict = {"creado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "commit": commit_actual()}
    nombre_base = "(sin base)"
    if not args.sin_base:
        origen = args.base or bk.ruta_base_por_defecto()
        if not origen.is_file():
            print(f"No existe la base de origen: {origen}", file=sys.stderr)
            return 2
        sensibles = columnas_sensibles(origen)
        r = bk.hacer_respaldo(origen, destino, retencion=3)
        v = bk.verificar(Path(r["respaldo"]), contra=origen)
        if not v.get("ok"):
            print(f"El respaldo NO pasó la verificación: {v}", file=sys.stderr)
            return 1
        nombre_base = Path(r["respaldo"]).name
        manifiesto["base"] = {"archivo": nombre_base, "bytes": r["bytes"], "sha256": r["sha256"], "verificada": True, "columnas_que_suenan_a_secreto": sensibles}
        print(f"base: {nombre_base} ({r['bytes'] / 1e6:.0f} MB, verificada). Columnas con nombre sensible (solo nombres): {len(sensibles)}")
    if not args.sin_datos:
        manifiesto["datos_del_modelo"] = empaquetar_datos(destino)
        print(f"datos del modelo: {manifiesto['datos_del_modelo']['archivos']} archivos, {manifiesto['datos_del_modelo']['bytes'] / 1e6:.0f} MB")
    plantilla_env(destino)
    (destino / "MANIFIESTO.json").write_text(json.dumps(manifiesto, indent=2, ensure_ascii=False), encoding="utf-8")
    (destino / "LEEME.txt").write_text(LEEME.format(fecha=manifiesto["creado_utc"], commit=manifiesto["commit"], base=nombre_base), encoding="utf-8")
    print(f"paquete listo en {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
