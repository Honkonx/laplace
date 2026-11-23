"""D-4 (prueba larga en WSL): el puntero del modelo vigente guardaba la ruta ABSOLUTA de la máquina donde se entrenó (una ruta de Windows con unidad y carpetas). En otra máquina (Linux, otra PC) el modelo propio no se encontraba y el sistema caía
en silencio al respaldo Dixon-Coles. Ahora, si la ruta guardada no existe, el artefacto se busca por nombre en la carpeta de artefactos; la huella SHA-256 sigue decidiendo si es el mismo archivo."""
from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pytest

from backend.api.ml.laplace import registro

ARTEFACTO = {"familia": "prueba", "valor": 42}


@pytest.fixture()
def carpeta(tmp_path, monkeypatch):
    monkeypatch.setattr(registro, "RUTA_ARTEFACTOS", tmp_path)
    registro._cache_puntero.clear()
    texto = json.dumps(ARTEFACTO)
    (tmp_path / "laplace-prueba-v1.json").write_text(texto, encoding="utf-8")
    yield tmp_path, hashlib.sha256(texto.encode()).hexdigest()
    registro._cache_puntero.clear()


def _puntero(carpeta, ruta: str, sha: str) -> None:
    (carpeta / registro.PUNTERO).write_text(json.dumps({"id": 1, "nombre": "laplace-prueba", "version": "v1", "estado": "activo", "ruta": ruta, "sha256": sha}), encoding="utf-8")
    registro._cache_puntero.clear()


@pytest.mark.parametrize("ruta", [
    "E:\\proyectos\\laplace\\backend\\api\\ml\\artefactos\\laplace\\laplace-prueba-v1.json",   # Windows de otra máquina
    "/srv/laplace/backend/api/ml/artefactos/laplace/laplace-prueba-v1.json",                          # Linux de otra máquina
])
def test_el_puntero_con_la_ruta_de_otra_maquina_se_resuelve_por_nombre(carpeta, ruta):
    carpeta_, sha = carpeta
    _puntero(carpeta_, ruta, sha)
    info, artefacto = registro.cargar_vigente_archivo()
    assert info is not None and artefacto == ARTEFACTO


def test_la_huella_sigue_mandando_aunque_el_archivo_se_encuentre_por_nombre(carpeta):
    carpeta_, _sha = carpeta
    _puntero(carpeta_, "C:\\otra\\laplace-prueba-v1.json", "0" * 64)
    assert registro.cargar_vigente_archivo() == (None, None)


def test_la_ruta_absoluta_valida_sigue_funcionando(carpeta):
    carpeta_, sha = carpeta
    _puntero(carpeta_, str(carpeta_ / "laplace-prueba-v1.json"), sha)
    assert registro.cargar_vigente_archivo()[1] == ARTEFACTO


def test_sin_el_archivo_en_ningun_sitio_degrada_en_vez_de_explotar(carpeta):
    carpeta_, sha = carpeta
    _puntero(carpeta_, "C:\\otra\\no-existe.json", sha)
    assert registro.cargar_vigente_archivo() == (None, None)


def test_el_artefacto_de_la_base_registrado_en_otra_maquina_tambien_se_encuentra(carpeta):
    carpeta_, sha = carpeta
    modelo = SimpleNamespace(artefacto_ruta="E:\\laplace\\laplace-prueba-v1.json", artefacto_sha256=sha)
    assert registro.cargar_artefacto(modelo) == ARTEFACTO
    assert registro.cargar_artefacto(SimpleNamespace(artefacto_ruta="C:\\otra\\laplace-prueba-v1.json", artefacto_sha256="1" * 64)) is None
