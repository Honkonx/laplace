"""Scripts de Termux (termux/ y los de la raíz): sintaxis, que no dependan del bit de ejecución, que no lleven texto personal y que el flujo de instalación se comporte
en seco con un Termux falso (un PREFIX con un `pkg` de mentira). No instala nada ni toca Internet."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPTS_RAIZ = ["instalar-termux.sh", "configurar-termux.sh", "iniciar-termux.sh"]
SCRIPTS = sorted(p.name for p in (RAIZ / "termux").glob("*.sh")) if (RAIZ / "termux").is_dir() else []


def _bash() -> str | None:
    if sys.platform == "win32":
        git_bash = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe"
        return str(git_bash) if git_bash.is_file() else None   # el bash.exe de System32 es el de WSL: no sirve para esto
    return shutil.which("bash")


BASH = _bash()
sin_bash = pytest.mark.skipif(BASH is None, reason="no hay un bash utilizable")
sin_termux = pytest.mark.skipif(not (RAIZ / "termux" / "comun.sh").is_file(), reason="este árbol no trae termux/")


def _texto(ruta: Path) -> str:
    return ruta.read_text(encoding="utf-8")


@sin_termux
def test_termux_solo_lleva_scripts():
    ajenos = [p.name for p in (RAIZ / "termux").iterdir() if p.is_file() and p.suffix not in {".sh", ".py"}]
    assert not ajenos, f"termux/ solo lleva scripts (la documentación va en docs/termux/): {ajenos}"
    assert not [p for p in (RAIZ / "termux").iterdir() if p.is_dir() and p.name != "__pycache__"], "termux/ no lleva subcarpetas"


@sin_termux
@sin_bash
@pytest.mark.parametrize("ruta", [f"termux/{n}" for n in SCRIPTS] + SCRIPTS_RAIZ)
def test_cada_script_pasa_la_sintaxis_de_bash(ruta):
    r = subprocess.run([BASH, "-n", str(RAIZ / ruta)], capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr


@sin_termux
def test_los_scripts_no_se_llaman_entre_si_dependiendo_del_bit_de_ejecucion():
    """El repositorio público se arma desde Windows, donde el bit de ejecución no se conserva: todo script llama a otro con `bash`."""
    directas = re.compile(r'^\s*(?:exec |ejecutar )?"\$(?:DIR|TERMUX_DIR)/[^"]+\.sh"', re.MULTILINE)
    culpables = [n for n in [*(f"termux/{s}" for s in SCRIPTS), *SCRIPTS_RAIZ] if directas.search(_texto(RAIZ / n))]
    assert not culpables, culpables


@sin_termux
def test_el_instalador_da_el_bit_de_ejecucion_a_los_scripts():
    assert 'chmod +x "$PROYECTO"/termux/*.sh' in _texto(RAIZ / "instalar-termux.sh")


@sin_termux
def test_los_scripts_y_sus_documentos_no_llevan_texto_personal_ni_de_otro_proyecto():
    archivos = [*(RAIZ / "termux").glob("*.sh"), *(RAIZ / "termux").glob("*.py"), *(RAIZ / n for n in SCRIPTS_RAIZ), *(RAIZ / "docs" / "termux").glob("*.md")]
    # «KAIROS» en mayúsculas es el nombre real de variables del proyecto (VITE_KAIROS_BACKEND_URL): el del otro proyecto va como «Kairós» o «Kairos»
    prohibidos = re.compile(r"Kair[oó]s|para-pc|[Ee]quipo (?:probado|de pruebas)|C:\\Users|/home/[a-z]+/|\b192\.168\.|\bhonkon\.(?:shop|com)\b")
    hallazgos = [f"{a.relative_to(RAIZ)}: {m.group(0)}" for a in archivos for m in [prohibidos.search(_texto(a))] if m]
    assert not hallazgos, hallazgos


@sin_termux
def test_los_enlaces_de_los_documentos_de_termux_existen():
    docs = RAIZ / "docs" / "termux"
    if not docs.is_dir():
        pytest.skip("sin docs/termux")
    rotos = []
    for f in docs.glob("*.md"):
        for m in re.finditer(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", _texto(f)):
            destino = m.group(1)
            if destino.startswith(("http:", "https:", "mailto:")):
                continue
            if not (f.parent / destino).resolve().exists():
                rotos.append(f"{f.name} -> {destino}")
    assert not rotos, rotos


@sin_termux
def test_en_git_los_scripts_de_termux_tienen_el_bit_de_ejecucion():
    r = subprocess.run(["git", "ls-files", "-s", "termux", *SCRIPTS_RAIZ], cwd=RAIZ, capture_output=True, text=True, check=False)
    if r.returncode != 0 or not r.stdout.strip():
        pytest.skip("sin git (carpeta exportada)")
    sin_bit = [linea.split("\t")[1] for linea in r.stdout.splitlines() if linea.endswith((".sh", ".py")) and not linea.startswith("100755")]
    assert not sin_bit, f"sin bit de ejecución en git: {sin_bit}"


# ---------------------------------------------------------------- flujo en seco con un Termux falso


@pytest.fixture()
def termux_falso(tmp_path):
    proyecto = tmp_path / "Laplace"
    (proyecto / "backend").mkdir(parents=True)
    (proyecto / "backend" / "requirements.txt").write_text("", encoding="utf-8")
    shutil.copytree(RAIZ / "termux", proyecto / "termux", ignore=shutil.ignore_patterns("__pycache__"))
    for n in SCRIPTS_RAIZ:
        shutil.copy2(RAIZ / n, proyecto / n)
    prefijo = tmp_path / "prefix"
    (prefijo / "bin").mkdir(parents=True)
    (prefijo / "etc" / "apt").mkdir(parents=True)
    pkg = prefijo / "bin" / "pkg"
    pkg.write_text('#!/bin/sh\necho "[pkg falso] $*"\n', encoding="utf-8")
    pkg.chmod(0o755)
    entorno = {**os.environ, "PREFIX": prefijo.as_posix(), "HOME": (tmp_path / "home").as_posix(), "LC_ALL": "C.UTF-8"}
    (tmp_path / "home").mkdir()
    return proyecto, entorno


def _correr(proyecto, entorno, *args):
    return subprocess.run([BASH, *args], cwd=proyecto, env=entorno, capture_output=True, text=True, timeout=60, check=False)


def _es_arm() -> bool:
    return subprocess.run([BASH, "-c", "uname -m"], capture_output=True, text=True, check=False).stdout.strip() in {"aarch64", "arm64"}


@sin_termux
@sin_bash
def test_una_arquitectura_no_probada_se_rechaza_con_un_mensaje_claro_y_forzar_la_acepta(termux_falso):
    proyecto, entorno = termux_falso
    if _es_arm():
        pytest.skip("esta máquina es ARM: la arquitectura sí está probada")
    r = _correr(proyecto, entorno, "termux/preparar-entorno.sh", "detectar")
    assert r.returncode != 0 and "no soportada" in (r.stdout + r.stderr)
    r = _correr(proyecto, entorno, "termux/preparar-entorno.sh", "detectar", "--forzar")
    assert r.returncode == 0 and "Entorno detectado" in r.stdout and "Modo recomendado" in r.stdout


@sin_termux
@sin_bash
def test_instalar_proot_en_seco_usa_bash_para_llamar_al_script_del_modo(termux_falso):
    proyecto, entorno = termux_falso
    r = _correr(proyecto, entorno, "termux/preparar-entorno.sh", "instalar", "--modo", "proot", "--proyecto", "--con-web", "--forzar", "--dry-run")
    salida = r.stdout + r.stderr
    assert r.returncode == 0, salida
    assert "[dry-run] pkg install -y proot-distro" in salida
    assert re.search(r"\[dry-run\] bash .+proot\.sh instalar --sin-asistente --con-web", salida), salida   # la ruta puede llevar espacios


@sin_termux
@sin_bash
def test_un_modo_desconocido_falla_diciendo_cuales_hay(termux_falso):
    proyecto, entorno = termux_falso
    r = _correr(proyecto, entorno, "termux/preparar-entorno.sh", "instalar", "--modo", "foo")
    assert r.returncode != 0 and "Modo desconocido" in (r.stdout + r.stderr)
    r = _correr(proyecto, entorno, "instalar-termux.sh", "--modo", "foo")
    assert r.returncode != 0 and "Modo desconocido" in (r.stdout + r.stderr)


@sin_termux
@sin_bash
def test_el_modo_nativo_sin_el_repositorio_glibc_dice_como_añadirlo(termux_falso):
    proyecto, entorno = termux_falso
    r = _correr(proyecto, entorno, "termux/preparar-entorno.sh", "instalar", "--modo", "nativo", "--forzar", "--dry-run")
    salida = r.stdout + r.stderr
    assert r.returncode != 0 and "--glibc" in salida and "termux-glibc" in salida


@sin_termux
@sin_bash
def test_la_ayuda_del_instalador_se_muestra(termux_falso):
    proyecto, entorno = termux_falso
    r = _correr(proyecto, entorno, "instalar-termux.sh", "--help")
    assert r.returncode == 0 and "Uso:" in r.stdout and "--con-web" in r.stdout


@sin_termux
@sin_bash
def test_cloudflare_sin_token_dice_como_configurarlo_y_no_lo_inventa(termux_falso):
    proyecto, entorno = termux_falso
    r = _correr(proyecto, entorno, "termux/cloudflare.sh", "estado")
    assert r.returncode != 0 and "sin token configurado" in (r.stdout + r.stderr)
