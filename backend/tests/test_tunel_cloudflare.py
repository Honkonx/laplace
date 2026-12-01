"""Control del conector Cloudflare del lanzador (`laplace tunnel`): sin conector real, con el límite de procesos simulado.
Lo que más importa: el token nunca va en la línea de comandos ni en la salida, no se señala un PID ajeno y no se inicia sin las condiciones."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[2]
TOKEN = "TOKEN-SECRETO-DE-PRUEBA-0123456789"


@pytest.fixture()
def laplace(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("laplace_tunel_prueba", RAIZ / "install" / "comun" / "laplace.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    monkeypatch.setattr(modulo, "RAIZ", tmp_path)
    monkeypatch.setattr(modulo, "PIDS", tmp_path / "runtime" / "pids")
    monkeypatch.setattr(modulo, "LOGS", tmp_path / "backend" / "logs")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    return modulo


def _con_token(tmp_path, linea="CLOUDFLARE_TUNNEL_TOKEN_FILE=.secrets/tunnel"):
    (tmp_path / ".secrets").mkdir()
    (tmp_path / ".secrets" / "tunnel").write_text(TOKEN, encoding="utf-8")
    (tmp_path / ".env").write_text(f"OTRA=1\n{linea}\n", encoding="utf-8")


def _ayuda(texto):
    return lambda *a, **k: SimpleNamespace(returncode=0, stdout=texto, stderr="")


def test_la_ruta_del_token_sale_del_env_relativa_a_la_raiz_y_sin_comillas(laplace, tmp_path):
    _con_token(tmp_path, 'CLOUDFLARE_TUNNEL_TOKEN_FILE=".secrets/tunnel"')
    assert laplace._archivo_token_cloudflare() == (tmp_path / ".secrets" / "tunnel").resolve()


def test_sin_la_variable_no_hay_ruta_de_token(laplace, tmp_path):
    (tmp_path / ".env").write_text("OTRA=1\n", encoding="utf-8")
    assert laplace._archivo_token_cloudflare() is None


def test_el_estado_sin_conector_dice_apagado_y_devuelve_1(laplace, capsys):
    assert laplace.tunel_cloudflare("estado") == 1
    assert "apagado" in capsys.readouterr().out


def test_sin_cloudflared_en_el_path_no_inicia(laplace, tmp_path, monkeypatch, capsys):
    _con_token(tmp_path)
    monkeypatch.setattr(laplace.shutil, "which", lambda nombre: None)
    assert laplace.tunel_cloudflare("iniciar") == 1
    assert "No se encontró cloudflared" in capsys.readouterr().out


def test_una_version_sin_token_file_no_inicia(laplace, tmp_path, monkeypatch, capsys):
    _con_token(tmp_path)
    monkeypatch.setattr(laplace.shutil, "which", lambda nombre: "/usr/bin/cloudflared")
    monkeypatch.setattr(laplace.subprocess, "run", _ayuda("usage: cloudflared tunnel run [--token TOKEN]"))
    assert laplace.tunel_cloudflare("iniciar") == 1
    assert "--token-file" in capsys.readouterr().out


def test_sin_archivo_de_token_no_inicia_y_no_imprime_nada_secreto(laplace, tmp_path, monkeypatch, capsys):
    (tmp_path / ".env").write_text("OTRA=1\n", encoding="utf-8")
    monkeypatch.setattr(laplace.shutil, "which", lambda nombre: "/usr/bin/cloudflared")
    monkeypatch.setattr(laplace.subprocess, "run", _ayuda("--token-file string"))
    assert laplace.tunel_cloudflare("iniciar") == 1
    assert "CLOUDFLARE_TUNNEL_TOKEN_FILE" in capsys.readouterr().out


def test_un_archivo_de_token_vacio_no_inicia(laplace, tmp_path, monkeypatch):
    _con_token(tmp_path)
    (tmp_path / ".secrets" / "tunnel").write_text("  \n", encoding="utf-8")
    monkeypatch.setattr(laplace.shutil, "which", lambda nombre: "/usr/bin/cloudflared")
    monkeypatch.setattr(laplace.subprocess, "run", _ayuda("--token-file string"))
    assert laplace.tunel_cloudflare("iniciar") == 1


def test_inicia_con_token_file_y_el_token_nunca_aparece_en_los_argumentos_ni_en_la_salida(laplace, tmp_path, monkeypatch, capsys):
    _con_token(tmp_path)
    lanzados = []
    monkeypatch.setattr(laplace.shutil, "which", lambda nombre: "/usr/bin/cloudflared")
    monkeypatch.setattr(laplace.subprocess, "run", _ayuda("--token-file string"))
    monkeypatch.setattr(laplace.subprocess, "Popen", lambda args, **k: lanzados.append(args) or SimpleNamespace(pid=4242))
    monkeypatch.setattr(laplace, "_es_cloudflared", lambda pid: True)
    monkeypatch.setattr(laplace.time, "sleep", lambda s: None)
    assert laplace.tunel_cloudflare("iniciar") == 0
    args = lanzados[0]
    assert "--token-file" in args and str(tmp_path / ".secrets" / "tunnel") in args and "--no-autoupdate" in args
    assert TOKEN not in " ".join(args) and TOKEN not in capsys.readouterr().out
    assert (tmp_path / "runtime" / "pids" / "cloudflared.pid").read_text() == "4242"


def test_si_el_conector_se_cierra_al_iniciar_no_deja_el_pid_y_lo_dice(laplace, tmp_path, monkeypatch, capsys):
    _con_token(tmp_path)
    monkeypatch.setattr(laplace.shutil, "which", lambda nombre: "/usr/bin/cloudflared")
    monkeypatch.setattr(laplace.subprocess, "run", _ayuda("--token-file string"))
    monkeypatch.setattr(laplace.subprocess, "Popen", lambda args, **k: SimpleNamespace(pid=4242))
    monkeypatch.setattr(laplace, "_es_cloudflared", lambda pid: False)
    monkeypatch.setattr(laplace.time, "sleep", lambda s: None)
    assert laplace.tunel_cloudflare("iniciar") == 1
    assert not (tmp_path / "runtime" / "pids" / "cloudflared.pid").exists()
    assert "se cerró al iniciar" in capsys.readouterr().out


def test_no_se_inicia_un_segundo_conector_si_ya_hay_uno_propio(laplace, tmp_path, monkeypatch, capsys):
    _con_token(tmp_path)
    (tmp_path / "runtime" / "pids").mkdir(parents=True)
    (tmp_path / "runtime" / "pids" / "cloudflared.pid").write_text("777")
    monkeypatch.setattr(laplace, "_es_cloudflared", lambda pid: pid == 777)
    monkeypatch.setattr(laplace.subprocess, "Popen", lambda *a, **k: pytest.fail("lanzó un segundo conector"))
    assert laplace.tunel_cloudflare("iniciar") == 0
    assert "ya está iniciado" in capsys.readouterr().out


def test_detener_no_senala_un_proceso_ajeno_con_el_mismo_pid(laplace, tmp_path, monkeypatch):
    """Un PID reutilizado por otro programa no debe recibir la señal: se comprueba el ejecutable y el archivo de token."""
    (tmp_path / "runtime" / "pids").mkdir(parents=True)
    pid_file = tmp_path / "runtime" / "pids" / "cloudflared.pid"
    pid_file.write_text("999")
    monkeypatch.setattr(laplace, "_es_cloudflared", lambda pid: False)
    monkeypatch.setattr(laplace, "_matar", lambda pid: pytest.fail("señaló un proceso que no es el conector"))
    assert laplace.tunel_cloudflare("detener") == 0
    assert not pid_file.exists()


def test_detener_si_es_el_conector_lo_apaga(laplace, tmp_path, monkeypatch):
    (tmp_path / "runtime" / "pids").mkdir(parents=True)
    (tmp_path / "runtime" / "pids" / "cloudflared.pid").write_text("555")
    muertos = []
    monkeypatch.setattr(laplace, "_es_cloudflared", lambda pid: True)
    monkeypatch.setattr(laplace, "_matar", muertos.append)
    assert laplace.tunel_cloudflare("detener") == 0 and muertos == [555]


def test_una_accion_desconocida_devuelve_2(laplace):
    assert laplace.tunel_cloudflare("reiniciar") == 2


@pytest.mark.skipif(sys.platform == "win32", reason="la identidad por /proc/<pid>/cmdline es de Linux y Termux")
def test_la_identidad_exige_ejecutable_token_file_y_la_ruta_exacta(laplace, tmp_path, monkeypatch):
    _con_token(tmp_path)
    archivo = str(tmp_path / ".secrets" / "tunnel")
    casos = {
        "bueno": (["/usr/bin/cloudflared", "tunnel", "--no-autoupdate", "run", "--token-file", archivo], True),
        "otro ejecutable": (["/usr/bin/python3", "tunnel", "run", "--token-file", archivo], False),
        "otra ruta de token": (["/usr/bin/cloudflared", "tunnel", "run", "--token-file", "/tmp/otro"], False),
        "sin token-file": (["/usr/bin/cloudflared", "tunnel", "run"], False),
    }
    for nombre, (argumentos, esperado) in casos.items():
        crudo = b"\0".join(a.encode() for a in argumentos) + b"\0"
        monkeypatch.setattr(Path, "read_bytes", lambda self, crudo=crudo: crudo)
        assert laplace._es_cloudflared(1) is esperado, nombre
