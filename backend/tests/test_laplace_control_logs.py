"""DEB-6: `laplace logs` lee los archivos de backend/logs/ y, si no hay (servicios de systemd), recurre a journalctl."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture()
def control(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("laplace_control", RAIZ / "install" / "comun" / "laplace.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    monkeypatch.setattr(modulo, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(modulo, "ES_WINDOWS", False)
    return modulo


def _simular(monkeypatch, control, systemd_tiene: set[tuple[str, ...]]):
    llamadas = []
    monkeypatch.setattr(control.shutil, "which", lambda x: f"/usr/bin/{x}")

    def falso(cmd, **kw):
        llamadas.append(list(cmd))
        if cmd[0] == "systemctl":
            return SimpleNamespace(returncode=0 if tuple(cmd[1:-1]) in systemd_tiene else 1)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(control.subprocess, "run", falso)
    return llamadas


def test_sin_archivos_y_con_unidad_de_usuario_usa_journalctl_de_usuario(control, monkeypatch):
    llamadas = _simular(monkeypatch, control, {("--user", "cat")})
    assert control.logs("backend", 25) == 0
    assert ["journalctl", "--user", "-u", "laplace-backend.service", "-n", "25", "--no-pager"] in llamadas


def test_con_unidad_del_sistema_usa_journalctl_sin_user(control, monkeypatch):
    llamadas = _simular(monkeypatch, control, {("cat",)})
    control.logs("agente", 10)
    assert ["journalctl", "-u", "laplace-agente.service", "-n", "10", "--no-pager"] in llamadas


def test_si_hay_archivos_de_registro_se_leen_y_no_se_llama_a_journalctl(control, monkeypatch, capsys):
    llamadas = _simular(monkeypatch, control, {("--user", "cat")})
    control.LOGS.mkdir()
    (control.LOGS / "backend.out.log").write_text("uno\ndos\ntres\n", encoding="utf-8")
    control.logs("backend", 2)
    salida = capsys.readouterr().out
    assert "dos" in salida and "tres" in salida and "uno" not in salida
    assert llamadas == []


def test_sin_archivos_ni_unidad_dice_que_no_existe_todavia(control, monkeypatch, capsys):
    _simular(monkeypatch, control, set())
    control.logs("backend", 5)
    assert "(no existe todavía)" in capsys.readouterr().out


def test_en_windows_no_se_intenta_systemd(control, monkeypatch, capsys):
    llamadas = _simular(monkeypatch, control, {("--user", "cat")})
    monkeypatch.setattr(control, "ES_WINDOWS", True)
    control.logs("backend", 5)
    assert llamadas == [] and "(no existe todavía)" in capsys.readouterr().out


def test_un_systemctl_que_no_responde_no_rompe_el_comando(control, monkeypatch, capsys):
    monkeypatch.setattr(control.shutil, "which", lambda x: f"/usr/bin/{x}")

    def colgado(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 10)

    monkeypatch.setattr(control.subprocess, "run", colgado)
    assert control.logs("backend", 5) == 0
    assert "(no existe todavía)" in capsys.readouterr().out
