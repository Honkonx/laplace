"""Respaldo y verificación de la base SQLite de Laplace (Windows y Linux; solo biblioteca estándar).

  python backend/scripts/backup_laplace.py                         respalda la base de DATABASE_URL en backups/laplace/
  python backend/scripts/backup_laplace.py --base RUTA --destino DIR --retencion 14
  python backend/scripts/backup_laplace.py --verificar ARCHIVO.db.gz [--contra BASE]
                                                                    restaura en un archivo temporal, comprueba la integridad y, con --contra,
                                                                    compara el número de filas de cada tabla con la base de origen

Cómo respalda: usa la API de respaldo en línea de SQLite (`Connection.backup`), que es consistente aunque la base esté en uso con WAL (copiar el archivo no lo es);
comprime con gzip, escribe la huella SHA-256 al lado (`.sha256`) y conserva solo los `--retencion` respaldos más recientes de ese destino (por defecto 14; solo
borra respaldos que este mismo script creó). No toca la base de origen ni lee `.env` aparte de `DATABASE_URL`. Para PostgreSQL usa `infra/scripts/backup-postgres.sh`.

Importante (database-safety.md): un respaldo de la base REAL lo pide quien opera el sistema cada vez; las pruebas usan siempre una copia. Un respaldo no probado no cuenta: `--verificar`.
Sale con 0 si todo bien, 1 si algo falla y 2 si el uso es incorrecto.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PATRON = "laplace_*.db.gz"


def ruta_base_por_defecto() -> Path:
    """La base SQLite de `DATABASE_URL`; falla con un mensaje claro si es otro motor."""
    sys.path.insert(0, str(RAIZ))
    from backend.api.core.config import settings

    url = settings.DATABASE_URL
    if not url.startswith("sqlite:///"):
        raise SystemExit("DATABASE_URL no es SQLite: para PostgreSQL usa infra/scripts/backup-postgres.sh")
    ruta = Path(url.removeprefix("sqlite:///"))
    return ruta if ruta.is_absolute() else (RAIZ / ruta).resolve()


def _sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _tablas(con: sqlite3.Connection) -> list[str]:
    return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def conteos(ruta: Path) -> dict[str, int]:
    """Filas de cada tabla (abre la base en solo lectura)."""
    con = sqlite3.connect(f"file:{ruta.as_posix()}?mode=ro", uri=True)
    try:
        return {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in _tablas(con)}
    finally:
        con.close()


def hacer_respaldo(base: Path, destino: Path, retencion: int = 14, ahora: datetime | None = None) -> dict:
    if retencion < 1:
        raise ValueError("--retencion debe ser al menos 1")
    if not base.is_file():
        raise FileNotFoundError(f"No existe la base SQLite: {base}")
    # El respaldo trae toda la base (usuarios incluidos): carpeta 0700 y archivos 0600, sin depender del umask de quien lo corre (revision de seguridad 2026-11-18).
    destino.mkdir(mode=0o700, parents=True, exist_ok=True)
    marca = (ahora or datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M%S")
    final = destino / f"laplace_{marca}.db.gz"
    with tempfile.TemporaryDirectory(dir=destino) as tmp:
        copia = Path(tmp) / "copia.db"
        origen = sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True)
        try:
            salida = sqlite3.connect(copia)
            try:
                origen.backup(salida)          # consistente aunque la base esté en uso
            finally:
                salida.close()
        finally:
            origen.close()
        with copia.open("rb") as entrada, gzip.open(final, "wb", compresslevel=6) as comprimido:
            shutil.copyfileobj(entrada, comprimido)
    os.chmod(final, 0o600)
    huella = _sha256(final)
    Path(str(final) + ".sha256").write_text(f"{huella}  {final.name}\n", encoding="utf-8")
    borrados = _aplicar_retencion(destino, retencion)
    return {"origen": str(base), "respaldo": str(final), "sha256": huella, "bytes": final.stat().st_size, "retencion": retencion, "retirados": borrados}


def _aplicar_retencion(destino: Path, retencion: int) -> list[str]:
    todos = sorted(destino.glob(PATRON), key=lambda p: p.name, reverse=True)
    retirados = []
    for viejo in todos[retencion:]:
        viejo.unlink()
        Path(str(viejo) + ".sha256").unlink(missing_ok=True)
        retirados.append(viejo.name)
    return retirados


def verificar(archivo: Path, contra: Path | None = None) -> dict:
    """Comprueba la huella, restaura en un temporal, corre `PRAGMA integrity_check` y compara las filas por tabla con `contra` si se da."""
    resultado: dict = {"archivo": str(archivo), "ok": False}
    huella_guardada = Path(str(archivo) + ".sha256")
    if huella_guardada.is_file():
        esperada = huella_guardada.read_text(encoding="utf-8").split()[0]
        resultado["huella_coincide"] = _sha256(archivo) == esperada
        if not resultado["huella_coincide"]:
            resultado["error"] = "la huella SHA-256 no coincide: el archivo cambió o se dañó"
            return resultado
    with tempfile.TemporaryDirectory() as tmp:
        restaurada = Path(tmp) / "restaurada.db"
        with gzip.open(archivo, "rb") as comprimido, restaurada.open("wb") as salida:
            shutil.copyfileobj(comprimido, salida)
        con = sqlite3.connect(restaurada)
        try:
            integridad = con.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            con.close()
        resultado["integridad"] = integridad
        filas = conteos(restaurada)
    resultado["tablas"] = len(filas)
    resultado["filas_totales"] = sum(filas.values())
    if integridad != "ok":
        resultado["error"] = f"integrity_check: {integridad}"
        return resultado
    if contra is not None:
        origen = conteos(contra)
        difieren = {t: {"origen": origen.get(t), "restaurada": filas.get(t)} for t in sorted(set(origen) | set(filas)) if origen.get(t) != filas.get(t)}
        resultado["difieren"] = difieren
        if difieren:
            resultado["error"] = f"{len(difieren)} tabla(s) con distinto número de filas"
            return resultado
    resultado["ok"] = True
    return resultado


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Respaldo y verificación de la base SQLite de Laplace")
    ap.add_argument("--base", type=Path, help="base SQLite de origen (por defecto, la de DATABASE_URL)")
    ap.add_argument("--destino", type=Path, default=RAIZ / "backups" / "laplace", help="carpeta de los respaldos")
    ap.add_argument("--retencion", type=int, default=14, help="cuántos respaldos conservar (por defecto 14)")
    ap.add_argument("--verificar", type=Path, metavar="ARCHIVO", help="verifica un respaldo restaurándolo en un temporal")
    ap.add_argument("--contra", type=Path, help="con --verificar: base de origen con la que comparar el número de filas")
    a = ap.parse_args(argv)
    try:
        if a.verificar:
            r = verificar(a.verificar, a.contra)
        else:
            r = hacer_respaldo(a.base or ruta_base_por_defecto(), a.destino, a.retencion)
            r["ok"] = True
    except (FileNotFoundError, ValueError, OSError, sqlite3.Error) as e:
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        return 1
    print(json.dumps(r, ensure_ascii=False))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
