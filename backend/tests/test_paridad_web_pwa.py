"""DT-9: el frontend y la PWA no divergen sin que alguien lo decida (la diferencia normalizada de cada par copiado coincide con la línea base versionada)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import comprobar_paridad_web_pwa as paridad  # noqa: E402


def test_cada_par_copiado_tiene_la_diferencia_de_la_linea_base():
    base = json.loads(paridad.BASE.read_text(encoding="utf-8"))
    actual = paridad.calcular()
    assert set(base) == set(actual)
    cambiados = {p: (base[p], actual[p]) for p in actual if base[p] != actual[p]}
    assert not cambiados, f"web y PWA divergen distinto de la línea base: {cambiados}. Si es intencional: python backend/scripts/comprobar_paridad_web_pwa.py --actualizar"


def test_los_dos_archivos_de_cada_par_existen():
    for par, ruta in paridad.PARES.items():
        assert (paridad.RAIZ / "frontend" / ruta).is_file() and (paridad.RAIZ / "pwa" / ruta).is_file(), par


def test_la_normalizacion_ignora_imports_clases_y_espacios_pero_no_el_contenido():
    a = 'import { x } from "@/a";\n<div className="p-4  rounded">  Hola   mundo </div>\n'
    b = 'import { y } from "@/b/c";\n<div className="otra clase"> Hola mundo </div>\n'
    assert paridad.normalizar(a) == paridad.normalizar(b)
    assert paridad.normalizar(a) != paridad.normalizar(a.replace("Hola", "Chao"))


@pytest.mark.parametrize("par", sorted(paridad.PARES))
def test_la_diferencia_de_hoy_se_puede_leer(par):
    d = paridad.diferencia(par)
    assert isinstance(d, list) and all(isinstance(x, str) for x in d)
