"""`laplace cuotas` (AUT-36): ver, fijar y restablecer los topes desde la terminal, también con el backend apagado (escribe la base). Sobre la base de las migraciones."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from backend.api.core import cuotas
from backend.api.services import cuotas_admin as ca

RAIZ = Path(__file__).resolve().parents[2]


def _lanzador():
    spec = importlib.util.spec_from_file_location("laplace_control_cuotas", RAIZ / "install" / "comun" / "laplace.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture()
def terminal(base_migrada, monkeypatch):
    s = base_migrada("head")()
    monkeypatch.setattr(cuotas, "_leer_ajustes", lambda: ca.leer(s))
    cuotas.reiniciar_cache()
    lanzador = _lanzador()

    def ejecutar(*argumentos: str) -> int:
        return lanzador.cuotas_cmd(list(argumentos), abrir=lambda: s)

    yield ejecutar, s
    s.close()


def test_sin_argumentos_muestra_cada_tope_con_su_valor_y_cuanto_se_gasto_hoy(terminal, capsys):
    ejecutar, _ = terminal
    assert ejecutar() == 0
    salida = capsys.readouterr().out
    assert "bot_partidos_dia" in salida and "colector_peticiones_dia" in salida and "defecto" in salida and "40" in salida


def test_fijar_un_numero_lo_guarda_y_lo_muestra(terminal, capsys):
    ejecutar, s = terminal
    assert ejecutar("fijar", "bot_partidos_dia", "20") == 0
    assert cuotas.valor("bot_partidos_dia") == 20
    assert "20" in capsys.readouterr().out


def test_sin_limite_sin_confirmar_no_cambia_nada_y_con_confirmar_si(terminal, capsys):
    ejecutar, _ = terminal
    assert ejecutar("fijar", "colector_peticiones_dia", "sin-limite") == 1
    assert cuotas.valor("colector_peticiones_dia") == 8 and "confirm" in capsys.readouterr().out.lower()
    assert ejecutar("fijar", "colector_peticiones_dia", "sin-limite", "--confirmo") == 0
    assert cuotas.es_sin_limite("colector_peticiones_dia")


@pytest.mark.parametrize("argumentos", [("fijar", "no_existe", "5"), ("fijar", "bot_partidos_dia", "abc"), ("fijar", "bot_partidos_dia", "-3"), ("fijar", "bot_partidos_dia")])
def test_los_errores_dicen_que_paso_y_no_cambian_nada(terminal, capsys, argumentos):
    ejecutar, _ = terminal
    assert ejecutar(*argumentos) == 1
    assert capsys.readouterr().out.strip() and cuotas.valor("bot_partidos_dia") == 40


def test_restablecer_una_o_todas(terminal):
    ejecutar, _ = terminal
    ejecutar("fijar", "bot_partidos_dia", "5")
    ejecutar("fijar", "ia_hipotesis_dia", "99")
    assert ejecutar("restablecer", "bot_partidos_dia") == 0 and cuotas.valor("bot_partidos_dia") == 40 and cuotas.valor("ia_hipotesis_dia") == 99
    assert ejecutar("restablecer") == 0 and cuotas.valor("ia_hipotesis_dia") == 12


def test_avisa_si_el_valor_supera_lo_que_la_fuente_dice_que_le_queda(terminal, capsys):
    from datetime import datetime

    from backend.api.db.cache import guardar_stats_cache

    ejecutar, s = terminal
    guardar_stats_cache(s, f"consumo:the_odds_api:{datetime.utcnow().strftime('%Y-%m-%d')}", "consumo", {"peticiones": 3, "restante_api": "10"}, ttl_horas_override=24)
    s.commit()
    assert ejecutar("fijar", "odds_refresco_dia", "50") == 0
    assert "queda" in capsys.readouterr().out.lower()


def test_la_ayuda_trae_ejemplos(terminal, capsys):
    ejecutar, _ = terminal
    assert ejecutar("ayuda") == 0
    salida = capsys.readouterr().out
    assert "laplace cuotas fijar" in salida and "sin-limite" in salida


def test_el_comando_real_funciona_en_un_proceso_nuevo_desde_otra_carpeta(tmp_path):
    """Ensayo del 2026-11-24: en las instalaciones `laplace cuotas` fallaba con «No module named backend» porque las pruebas lo llamaban desde un proceso que ya tenía el repositorio en el camino."""
    import subprocess
    import sys

    salida = subprocess.run([sys.executable, str(RAIZ / "install" / "comun" / "laplace.py"), "cuotas", "fijar", "no_existe", "5"], cwd=tmp_path, capture_output=True, text=True, timeout=120, check=False,
                            env={k: v for k, v in __import__("os").environ.items() if k != "PYTHONPATH"})
    assert salida.returncode == 1 and "No existe el tope" in salida.stdout and "ModuleNotFoundError" not in salida.stderr
