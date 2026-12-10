"""`backend/scripts/preparar_paquete_movil.py`: respalda la base sin tocarla, verifica la copia, lista solo NOMBRES de columnas sensibles y genera una plantilla de `.env` sin valores."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "backend" / "scripts"))

import preparar_paquete_movil as pq  # noqa: E402


def _base(ruta: Path) -> Path:
    con = sqlite3.connect(ruta)
    con.execute("create table usuarios (id integer primary key, nombre text, password_hash text)")
    con.execute("insert into usuarios (nombre, password_hash) values ('ana', 'valor-secreto-no-debe-salir')")
    con.execute("create table partidos (id integer primary key, local text)")
    con.executemany("insert into partidos (local) values (?)", [(f"E{i}",) for i in range(50)])
    con.commit()
    con.close()
    return ruta


def test_el_paquete_trae_la_base_verificada_el_manifiesto_la_plantilla_sin_valores_y_no_toca_el_origen(tmp_path, monkeypatch, capsys):
    origen = _base(tmp_path / "origen.db")
    antes = origen.read_bytes()
    destino = tmp_path / "paquete"
    monkeypatch.setattr(sys, "argv", ["preparar_paquete_movil.py", "--destino", str(destino), "--base", str(origen), "--sin-datos"])
    assert pq.main() == 0
    salida = capsys.readouterr().out
    assert "verificada" in salida and "valor-secreto-no-debe-salir" not in salida
    manifiesto = json.loads((destino / "MANIFIESTO.json").read_text(encoding="utf-8"))
    assert manifiesto["base"]["verificada"] is True and manifiesto["base"]["columnas_que_suenan_a_secreto"] == ["usuarios.password_hash"]
    assert "valor-secreto-no-debe-salir" not in json.dumps(manifiesto)
    assert list(destino.glob("laplace_*.db.gz")) and list(destino.glob("laplace_*.db.gz.sha256"))
    lineas = [x for x in (destino / "env.plantilla").read_text(encoding="utf-8").splitlines() if x and not x.startswith("#")]
    assert lineas and all(x.endswith("=") for x in lineas), "la plantilla solo lleva nombres, nunca valores"
    assert "prevuelo.sh" in (destino / "LEEME.txt").read_text(encoding="utf-8")
    assert origen.read_bytes() == antes, "el origen no se modifica"


def test_sin_base_de_origen_falla_con_codigo_2_y_un_mensaje(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["preparar_paquete_movil.py", "--destino", str(tmp_path / "p"), "--base", str(tmp_path / "no_existe.db"), "--sin-datos"])
    assert pq.main() == 2
    assert "No existe la base de origen" in capsys.readouterr().err


def test_los_datos_del_modelo_se_empaquetan_con_rutas_relativas_y_sin_cache_de_python(tmp_path, monkeypatch):
    raiz = tmp_path / "repo"
    (raiz / "backend" / "api" / "ml" / "artefactos" / "__pycache__").mkdir(parents=True)
    (raiz / "backend" / "api" / "ml" / "artefactos" / "modelo.json").write_text("{}", encoding="utf-8")
    (raiz / "backend" / "api" / "ml" / "artefactos" / "__pycache__" / "x.pyc").write_bytes(b"x")
    monkeypatch.setattr(pq, "RAIZ", raiz)
    destino = tmp_path / "salida"
    destino.mkdir()
    info = pq.empaquetar_datos(destino)
    import tarfile

    with tarfile.open(destino / "datos_del_modelo.tar.gz") as t:
        nombres = t.getnames()
    assert nombres == ["backend/api/ml/artefactos/modelo.json"] and info["archivos"] == 1
