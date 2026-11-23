"""ING-2: no aparecen `except` anchos nuevos que se traguen el error sin dejar rastro (la línea base está en excepciones_mudas_base.json)."""
from __future__ import annotations

import importlib.util
import json
from collections import Counter
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def herramienta():
    spec = importlib.util.spec_from_file_location("excepciones_mudas", RAIZ / "backend" / "scripts" / "excepciones_mudas.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _firmas(mudas) -> Counter:
    return Counter((m["archivo"], m["firma"]) for m in mudas)


def test_no_hay_excepciones_mudas_nuevas(herramienta):
    base = json.loads(herramienta.BASE.read_text(encoding="utf-8"))
    _total, ahora = herramienta.contar()
    nuevas = _firmas(ahora) - _firmas(base["mudas"])
    assert not nuevas, (
        "Hay `except Exception` nuevos que no registran ni relanzan (un error tragado en silencio oculta fallos reales). Haz que registren (log.warning o log.exception), "
        f"relancen o devuelvan su motivo. Nuevos: {sorted(nuevas)}")


def test_la_herramienta_reconoce_un_except_mudo_y_uno_que_registra(herramienta, tmp_path):
    import ast

    mudo = ast.parse("try:\n    x()\nexcept Exception:\n    pass\n").body[0].handlers[0]
    registra = ast.parse("try:\n    x()\nexcept Exception:\n    log.warning('falló', exc_info=True)\n").body[0].handlers[0]
    relanza = ast.parse("try:\n    x()\nexcept Exception:\n    raise\n").body[0].handlers[0]
    estrecho = ast.parse("try:\n    x()\nexcept KeyError:\n    pass\n").body[0].handlers[0]
    assert herramienta.es_amplia(mudo) and not herramienta.registra(mudo)
    assert herramienta.registra(registra) and herramienta.registra(relanza)
    assert not herramienta.es_amplia(estrecho)


def test_un_except_mudo_agregado_a_proposito_se_detecta(herramienta, tmp_path, monkeypatch):
    """Mutación: un archivo nuevo con un `except Exception: pass` hace crecer el recuento y la comparación con la base lo marca."""
    carpeta = tmp_path / "api"
    carpeta.mkdir()
    (carpeta / "nuevo.py").write_text("def f():\n    try:\n        g()\n    except Exception:\n        pass\n", encoding="utf-8")
    monkeypatch.setattr(herramienta, "CODIGO", carpeta)
    monkeypatch.setattr(herramienta, "RAIZ", tmp_path)
    total, mudas = herramienta.contar()
    assert total == 1 and len(mudas) == 1 and _firmas(mudas) - _firmas([]) != Counter()
