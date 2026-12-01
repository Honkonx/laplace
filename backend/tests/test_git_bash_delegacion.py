"""En Git Bash (Windows) los scripts `.sh` de la raíz delegan en su `.bat`; en Linux, macOS y WSL siguen su camino de siempre.
Hallazgo del 2026-11-30: `bash instalar.sh` en Git Bash fallaba con «Sistema no soportado: MINGW64_NT…» aunque `instalar.bat` sí funciona allí."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="necesita bash")


def _preparar(tmp_path: Path, uname: str) -> dict:
    """Copia los scripts de la raíz a una carpeta de prueba con un `.bat` de mentira y un `uname` falso al principio del PATH."""
    for nombre in ("instalar", "configurar", "iniciar", "laplace"):
        shutil.copy(RAIZ / f"{nombre}.sh", tmp_path / f"{nombre}.sh")
        stub = tmp_path / f"{nombre}.bat"
        if os.name == "nt":
            stub.write_bytes(f"@echo off\r\necho BAT-{nombre} %*\r\n".encode())
        else:
            stub.write_text(f'#!/usr/bin/env bash\necho "BAT-{nombre} $@"\n', encoding="utf-8")
            stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    falso = tmp_path / "bin"
    falso.mkdir()
    programa = falso / "uname"
    programa.write_text(f'#!/usr/bin/env bash\n[ "$1" = "-s" ] && echo {uname} || echo x86_64\n', encoding="utf-8", newline="\n")
    programa.chmod(programa.stat().st_mode | stat.S_IEXEC)
    entorno = dict(os.environ)
    entorno["PATH"] = str(falso) + os.pathsep + entorno["PATH"]
    return entorno


def _correr(tmp_path: Path, script: str, entorno: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([BASH, str(tmp_path / script), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", env=entorno, timeout=60, check=False, cwd=tmp_path)


def test_en_git_bash_instalar_traduce_las_opciones_y_usa_el_bat(tmp_path):
    entorno = _preparar(tmp_path, "MINGW64_NT-10.0-26300")
    r = _correr(tmp_path, "instalar.sh", entorno, "--sin-asistente", "--con-web", "--con-ml", "--rehacer")
    assert r.returncode == 0, r.stderr
    assert "BAT-instalar -SinAsistente -ConWeb -ConML -Rehacer" in r.stdout
    assert "Sistema no soportado" not in (r.stdout + r.stderr)


@pytest.mark.parametrize("script,args,esperado", [
    ("configurar.sh", ("--estado",), "BAT-configurar --estado"),
    ("iniciar.sh", ("--lan",), "BAT-iniciar --lan"),
    ("laplace.sh", ("estado",), "BAT-laplace estado"),
])
def test_en_git_bash_los_demas_scripts_usan_su_bat(tmp_path, script, args, esperado):
    entorno = _preparar(tmp_path, "MSYS_NT-10.0")
    r = _correr(tmp_path, script, entorno, *args)
    assert r.returncode == 0 and esperado in r.stdout, r.stdout + r.stderr


def test_en_linux_no_se_usa_el_bat(tmp_path):
    """Con `uname` = Linux el script sigue su camino normal: aquí, sin instalación, avisa que falta instalar y no toca el .bat."""
    entorno = _preparar(tmp_path, "Linux")
    r = _correr(tmp_path, "laplace.sh", entorno, "estado")
    assert "BAT-laplace" not in r.stdout and "no está instalado" in r.stderr
