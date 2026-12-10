"""`backend/scripts/validar_catalogo_apis.py`: acepta un catálogo bien formado y rechaza cada defecto que debe detectar (se rompe a propósito cada regla)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "backend" / "scripts"))

import validar_catalogo_apis as v  # noqa: E402

CABECERA_E = "| " + " | ".join(v.COLUMNAS_ENDPOINTS) + " |\n|" + "---|" * len(v.COLUMNAS_ENDPOINTS)
FILA_E = "| /x | https://doc.example/x | 2026-12-09 | [C] | a | b | 1 | sí | usado siempre (a.py:1) | caché 24 h |"
CABECERA_C = "| " + " | ".join(v.COLUMNAS_CAMPOS) + " |\n|---|---|---|---|"
CABECERA_O = "| " + " | ".join(v.COLUMNAS_OPORTUNIDADES) + " |\n|" + "---|" * len(v.COLUMNAS_OPORTUNIDADES)


def _fuente(fila_e: str = FILA_E, fecha: str = "**Fecha de lectura:** 2026-12-09", sin_verificar: bool = True) -> str:
    return (f"# Catálogo\n{fecha}\n\n## Endpoints\n{CABECERA_E}\n{fila_e}\n\n## Campos\n{CABECERA_C}\n| f | /x | no usado | ninguno |\n\n"
            + ("## Sin verificar\nNada\n" if sin_verificar else ""))


def _carpeta(tmp_path, **cambios) -> Path:
    for archivo in v.FUENTES.values():
        (tmp_path / archivo).write_text(cambios.get(archivo, _fuente()), encoding="utf-8")
    (tmp_path / "INDEX.md").write_text(cambios.get("INDEX.md", " ".join(v.FUENTES.values())), encoding="utf-8")
    op = "".join(f"## {n}\n{CABECERA_O}\n| d | u | 0 | bajo | S | propuesta |\n\n" for n in v.FUENTES)
    (tmp_path / "OPORTUNIDADES.md").write_text(cambios.get("OPORTUNIDADES.md", op), encoding="utf-8")
    return tmp_path


def test_un_catalogo_bien_formado_pasa(tmp_path):
    assert v.validar(_carpeta(tmp_path)) == []
    assert v.main([str(tmp_path)]) == 0


@pytest.mark.parametrize("cambio, texto", [
    ({"bsd.md": _fuente(fecha="")}, "Fecha de lectura"),
    ({"bsd.md": _fuente(sin_verificar=False)}, "Sin verificar"),
    ({"bsd.md": _fuente(FILA_E.replace("https://doc.example/x", "doc/x"))}, "URL oficial"),
    ({"bsd.md": _fuente(FILA_E.replace("2026-12-09", "ayer"))}, "no es AAAA-MM-DD"),
    ({"bsd.md": _fuente(FILA_E.replace("[C]", "seguro"))}, "marca"),
    ({"bsd.md": _fuente(FILA_E.replace("usado siempre", "creo que se usa"))}, "clasificación"),
    ({"bsd.md": _fuente(FILA_E.replace("caché 24 h", ""))}, "destino"),
    ({"bsd.md": _fuente(FILA_E.replace("a | b", "a | b | c"))}, "celdas"),
    ({"INDEX.md": "nada"}, "INDEX.md no enlaza"),
    ({"OPORTUNIDADES.md": "# vacío"}, "falta la sección"),
])
def test_cada_defecto_se_detecta(tmp_path, cambio, texto):
    errores = v.validar(_carpeta(tmp_path, **cambio))
    assert any(texto in e for e in errores), errores
    assert v.main([str(tmp_path)]) == 1


def test_falta_un_catalogo(tmp_path):
    carpeta = _carpeta(tmp_path)
    (carpeta / "oddspapi.md").unlink()
    assert any("falta el catálogo de oddspapi" in e for e in v.validar(carpeta))


def test_una_carpeta_inexistente_es_un_defecto(tmp_path):
    assert v.validar(tmp_path / "no_existe")
