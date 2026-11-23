"""DEB-5: el respaldo de la base SQLite es consistente, comprimido, con huella y retención, y se verifica restaurándolo (siempre sobre una copia, nunca la base real)."""
from __future__ import annotations

import gzip
import importlib.util
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def respaldo():
    spec = importlib.util.spec_from_file_location("backup_laplace", RAIZ / "backend" / "scripts" / "backup_laplace.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture()
def base(tmp_path):
    ruta = tmp_path / "origen.db"
    con = sqlite3.connect(ruta)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE pronosticos (id INTEGER PRIMARY KEY, local TEXT, prob REAL)")
    con.execute("CREATE TABLE usuarios (id INTEGER PRIMARY KEY, nombre TEXT)")
    con.executemany("INSERT INTO pronosticos (local, prob) VALUES (?, ?)", [(f"Equipo {i}", i / 100) for i in range(250)])
    con.executemany("INSERT INTO usuarios (nombre) VALUES (?)", [(f"u{i}",) for i in range(12)])
    con.commit()
    con.close()
    return ruta


def test_el_respaldo_se_restaura_con_las_mismas_filas_y_su_huella(respaldo, base, tmp_path):
    r = respaldo.hacer_respaldo(base, tmp_path / "copias", ahora=datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc))
    archivo = Path(r["respaldo"])
    assert archivo.name == "laplace_20261118-120000.db.gz" and archivo.is_file() and Path(str(archivo) + ".sha256").is_file()
    v = respaldo.verificar(archivo, contra=base)
    assert v["ok"] and v["integridad"] == "ok" and v["tablas"] == 2 and v["filas_totales"] == 262 and v["huella_coincide"] is True and v["difieren"] == {}


def test_el_respaldo_es_consistente_con_una_escritura_abierta_en_wal(respaldo, base, tmp_path):
    escritor = sqlite3.connect(base)
    escritor.execute("BEGIN")
    escritor.execute("INSERT INTO usuarios (nombre) VALUES ('a medias')")          # transacción sin confirmar: no debe entrar al respaldo
    r = respaldo.hacer_respaldo(base, tmp_path / "copias")
    escritor.rollback()
    escritor.close()
    assert respaldo.verificar(Path(r["respaldo"]))["filas_totales"] == 262


def test_si_la_base_cambio_despues_la_verificacion_lo_detecta_por_tabla(respaldo, base, tmp_path):
    r = respaldo.hacer_respaldo(base, tmp_path / "copias")
    con = sqlite3.connect(base)
    con.execute("DELETE FROM pronosticos WHERE id <= 10")
    con.commit()
    con.close()
    v = respaldo.verificar(Path(r["respaldo"]), contra=base)
    assert v["ok"] is False and v["difieren"] == {"pronosticos": {"origen": 240, "restaurada": 250}} and "distinto número de filas" in v["error"]


def test_un_archivo_alterado_falla_por_su_huella(respaldo, base, tmp_path):
    r = respaldo.hacer_respaldo(base, tmp_path / "copias")
    archivo = Path(r["respaldo"])
    archivo.write_bytes(gzip.compress(b"no es una base"))                               # alguien lo cambió
    v = respaldo.verificar(archivo)
    assert v["ok"] is False and v["huella_coincide"] is False and "SHA-256" in v["error"]


def test_la_retencion_conserva_solo_los_mas_recientes_y_sus_huellas(respaldo, base, tmp_path):
    destino = tmp_path / "copias"
    inicio = datetime(2026, 11, 1, 3, 0, tzinfo=timezone.utc)
    for dia in range(6):
        respaldo.hacer_respaldo(base, destino, retencion=3, ahora=inicio + timedelta(days=dia))
    nombres = sorted(p.name for p in destino.glob("laplace_*.db.gz"))
    assert nombres == ["laplace_20261104-030000.db.gz", "laplace_20261105-030000.db.gz", "laplace_20261106-030000.db.gz"]
    assert len(list(destino.glob("*.sha256"))) == 3                                      # las huellas de los retirados también se van


def test_la_retencion_no_toca_archivos_ajenos(respaldo, base, tmp_path):
    destino = tmp_path / "copias"
    destino.mkdir()
    ajeno = destino / "mis_notas.txt"
    ajeno.write_text("no borrar")
    respaldo.hacer_respaldo(base, destino, retencion=1)
    respaldo.hacer_respaldo(base, destino, retencion=1, ahora=datetime.now(timezone.utc) + timedelta(days=1))
    assert ajeno.read_text() == "no borrar"


def test_no_inventa_respaldos_de_una_base_que_no_existe_ni_con_retencion_cero(respaldo, tmp_path):
    with pytest.raises(FileNotFoundError):
        respaldo.hacer_respaldo(tmp_path / "no_existe.db", tmp_path / "copias")
    with pytest.raises(ValueError):
        respaldo.hacer_respaldo(tmp_path / "x.db", tmp_path / "copias", retencion=0)


def test_la_linea_de_comandos_respalda_y_verifica_con_codigos_de_salida(respaldo, base, tmp_path, capsys):
    assert respaldo.main(["--base", str(base), "--destino", str(tmp_path / "c")]) == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["ok"] and salida["bytes"] > 0
    assert respaldo.main(["--verificar", salida["respaldo"], "--contra", str(base)]) == 0
    assert respaldo.main(["--base", str(tmp_path / "no.db"), "--destino", str(tmp_path / "c")]) == 1
    assert "FileNotFoundError" in capsys.readouterr().out


@pytest.mark.skipif(sys.platform == "win32", reason="los permisos POSIX no existen en Windows")
def test_el_respaldo_y_su_carpeta_no_son_legibles_por_otros(respaldo, base, tmp_path):
    anterior = os.umask(0o022)         # un umask abierto no debe filtrarse al respaldo
    try:
        destino = tmp_path / "resp"
        r = respaldo.hacer_respaldo(base, destino)
    finally:
        os.umask(anterior)
    assert (destino.stat().st_mode & 0o077) == 0
    assert (Path(r["respaldo"]).stat().st_mode & 0o077) == 0
