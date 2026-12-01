"""Inventario y borrado de copias de prueba (skill de limpieza de copias): clasifica por niveles y nunca toca la instalación de una persona,
las instalaciones de prueba con datos, el repositorio ni la carpeta pública. Trabaja sobre carpetas falsas, no sobre el disco real."""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ.joinpath(".claude", "skills", "limpiar-copias-de-prueba", "scripts", "inventario_copias.py")
pytestmark = pytest.mark.skipif(not SCRIPT.is_file(), reason="las skills de trabajo no viajan al repositorio público")


@pytest.fixture()
def inv():
    spec = importlib.util.spec_from_file_location("inventario_copias_prueba", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo        # un `dataclass` con anotaciones diferidas lo busca ahí
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture()
def disco(tmp_path):
    """Un directorio personal, una carpeta temporal y un repositorio falsos, con una carpeta de cada nivel."""
    hogar, temporal, repo, publica = tmp_path / "hogar", tmp_path / "temp", tmp_path / "repo", tmp_path / "publica"
    for carpeta in (hogar, temporal, repo / ".git", repo / "backend", repo / ".qa", publica):
        carpeta.mkdir(parents=True)

    def con_archivo(ruta: Path, dias: int = 0, bytes_: int = 2048) -> Path:
        ruta.mkdir(parents=True, exist_ok=True)
        archivo = ruta / "datos.bin"
        archivo.write_bytes(b"x" * bytes_)
        edad = time.time() - dias * 86400
        os.utime(archivo, (edad, edad))
        return ruta

    carpetas = {
        "laplace": con_archivo(hogar / "laplace"),                        # la instalación de una persona
        "prueba": con_archivo(hogar / "laplace-prueba-windows"),           # instalación de prueba con datos
        "debian": con_archivo(hogar / "laplace-debian"),
        "verif_hogar": con_archivo(hogar / "laplace-verif"),               # temporal en el directorio personal
        "pub": con_archivo(hogar / "pub-test"),
        "temp_laplace": con_archivo(temporal / "laplace_export_x"),        # temporal en Temp
        "temp_idwin": con_archivo(temporal / "idwin-abc"),
        "ajena": con_archivo(temporal / "otra-cosa"),                      # no es de Laplace
        "qa_vieja": con_archivo(repo / ".qa" / "portable", dias=30),
        "qa_reciente": con_archivo(repo / ".qa" / "dia", dias=1),
        "qa_bt": con_archivo(repo / ".qa" / "bt_ins1"),                    # de pytest: lo lleva limpiar_qa
    }
    return {"hogar": hogar, "temporal": temporal, "repo": repo, "publica": publica, **carpetas}


def _niveles(inv, d):
    return {c.ruta.name: c.nivel for c in inv.candidatas(d["repo"], d["hogar"], d["temporal"], d["publica"])}


def test_clasifica_cada_carpeta_en_su_nivel(inv, disco):
    n = _niveles(inv, disco)
    assert n["laplace-prueba-windows"] == "C" and n["laplace-debian"] == "C"
    assert n["laplace-verif"] == "A" and n["pub-test"] == "A" and n["laplace_export_x"] == "A" and n["idwin-abc"] == "A"
    assert n["portable"] == "B" and n["dia"] == "B"
    assert "laplace" not in n, "la carpeta `laplace` es la instalación de una persona: ni siquiera se lista como temporal"
    assert "otra-cosa" not in n and "bt_ins1" not in n


def test_la_instalacion_de_una_persona_no_se_puede_borrar_ni_a_proposito(inv, disco):
    d = disco
    for ruta in (d["laplace"], d["prueba"], d["debian"], d["repo"], d["repo"] / ".git", d["repo"] / ".qa", d["publica"], d["ajena"], d["qa_bt"]):
        assert inv._permitido_borrar(ruta, d["repo"], d["hogar"], d["temporal"], d["publica"]) is not None, ruta


def test_se_puede_borrar_lo_temporal_y_los_restos_de_qa(inv, disco):
    d = disco
    for ruta in (d["verif_hogar"], d["pub"], d["temp_laplace"], d["temp_idwin"], d["qa_vieja"], d["qa_reciente"]):
        assert inv._permitido_borrar(ruta, d["repo"], d["hogar"], d["temporal"], d["publica"]) is None, ruta


def test_aplicar_temporales_borra_solo_el_nivel_a(inv, disco, monkeypatch, capsys):
    d = disco
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: d["hogar"]))
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(d["temporal"]))
    codigo = inv.main(["--repo", str(d["repo"]), "--publica", str(d["publica"]), "--aplicar-temporales"])
    assert codigo == 0
    for borrada in (d["verif_hogar"], d["pub"], d["temp_laplace"], d["temp_idwin"]):
        assert not borrada.exists(), borrada
    for intacta in (d["laplace"], d["prueba"], d["debian"], d["ajena"], d["qa_vieja"], d["qa_reciente"], d["qa_bt"], d["repo"], d["publica"]):
        assert intacta.exists(), intacta
    assert "liberados" in capsys.readouterr().out


def test_borrar_rechaza_lo_que_no_le_toca(inv, disco, monkeypatch, capsys):
    d = disco
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: d["hogar"]))
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(d["temporal"]))
    for ruta in (d["laplace"], d["prueba"], d["publica"]):
        assert inv.main(["--repo", str(d["repo"]), "--publica", str(d["publica"]), "--borrar", str(ruta)]) == 1
        assert ruta.exists()
    assert "NO se borra" in capsys.readouterr().out
    assert inv.main(["--repo", str(d["repo"]), "--publica", str(d["publica"]), "--borrar", str(d["qa_vieja"])]) == 0
    assert not d["qa_vieja"].exists()


def test_medir_no_cuenta_dos_veces_lo_que_esta_detras_de_un_enlace(inv, tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "a.bin").write_bytes(b"x" * 1048576)
    carpeta = tmp_path / "carpeta"
    carpeta.mkdir()
    try:
        os.symlink(real, carpeta / "enlace", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("este sistema no deja crear enlaces simbólicos sin privilegios")
    megas, _ = inv.medir(carpeta)
    assert megas == 0.0
