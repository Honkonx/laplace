"""Operación continua en Termux (`termux/vigilar.sh`, `instalar-arranque.sh`, `prevuelo.sh`): se prueban con un `curl` falso y una copia del proyecto, sin red ni procesos reales de Laplace.

Plan docs/mejoras/infra/05 (MV-3, MV-4): el supervisor reinicia tras fallos seguidos con tope por hora y gracia, anota una línea de métricas por vuelta y rota los registros."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]


def _bash() -> str | None:
    if sys.platform == "win32":
        git_bash = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe"
        return str(git_bash) if git_bash.is_file() else None   # el bash.exe de System32 es el de WSL: no sirve para esto
    return shutil.which("bash")


BASH = _bash()
pytestmark = [
    pytest.mark.skipif(BASH is None, reason="no hay un bash utilizable"),
    pytest.mark.skipif(not (RAIZ / "termux" / "vigilar.sh").is_file(), reason="este árbol no trae termux/vigilar.sh"),
]


@pytest.fixture()
def proyecto(tmp_path):
    """Copia de `termux/` con un `curl` falso (función por BASH_ENV): responde el código de la variable CURL_CODIGO (por omisión 200) y un tiempo con coma decimal."""
    raiz = tmp_path / "Laplace"
    (raiz / "backend").mkdir(parents=True)
    shutil.copytree(RAIZ / "termux", raiz / "termux", ignore=shutil.ignore_patterns("__pycache__"))
    # Una función `curl` cargada por BASH_ENV gana a cualquier `curl` del PATH (en Git Bash las rutas propias de Git van antes que el PATH que se le pasa).
    falso = tmp_path / "curl_falso.sh"
    falso.write_text('curl() { printf "%s 0,123" "${CURL_CODIGO:-200}"; }\n', encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    entorno = {**os.environ, "HOME": home.as_posix(), "BASH_ENV": falso.as_posix(), "LC_ALL": "C.UTF-8",
               "LAPLACE_VIGILANTE_GRACIA": "0", "LAPLACE_REINICIO_CMD": f"echo reinicio >> '{(tmp_path / 'marca.txt').as_posix()}'"}
    return raiz, entorno, tmp_path / "marca.txt"


def _bash_correr(raiz, entorno, *args, **extra):
    return subprocess.run([BASH, *args], cwd=raiz, env={**entorno, **extra}, capture_output=True, text=True, timeout=60, check=False)


def _una_vez(raiz, entorno, **extra):
    r = _bash_correr(raiz, entorno, "termux/vigilar.sh", "una-vez", **extra)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def _filas(raiz):
    return (raiz / "backend" / "logs" / "vigilante.csv").read_text(encoding="utf-8").strip().splitlines()


def test_una_vuelta_sana_anota_una_linea_de_metricas_con_milisegundos_y_no_reinicia(proyecto):
    raiz, entorno, marca = proyecto
    _una_vez(raiz, entorno)
    filas = _filas(raiz)
    assert filas[0].startswith("ts_utc,backend_http,backend_ms,agente_http,agente_ms,rss_backend_mb")
    cabecera, dato = filas[0].split(","), filas[1].split(",")
    assert len(cabecera) == len(dato) == 11, "una fila con otra cantidad de campos rompería el informe del mes"
    assert dato[1] == "200" and dato[2] == "123" and dato[3] == "200" and dato[4] == "123"   # la coma decimal del tiempo se entiende
    assert not marca.exists()


def test_tres_fallos_seguidos_reinician_una_vez_y_se_anota(proyecto):
    raiz, entorno, marca = proyecto
    for _ in range(2):
        _una_vez(raiz, entorno, CURL_CODIGO="503")
    assert not marca.exists(), "con dos fallos todavía no se reinicia"
    _una_vez(raiz, entorno, CURL_CODIGO="503")
    assert marca.read_text(encoding="utf-8").count("reinicio") == 1
    eventos = (raiz / "backend" / "logs" / "vigilante.log").read_text(encoding="utf-8")
    assert "FALLO servicio=backend http=503 seguidos=3" in eventos and "REINICIO motivo=" in eventos
    assert (raiz / "runtime" / "vigilante" / "reinicios.log").read_text(encoding="utf-8").strip() != ""


def test_una_vuelta_sana_entre_fallos_reinicia_el_contador(proyecto):
    raiz, entorno, marca = proyecto
    for codigo in ("503", "503", "200", "503", "503"):
        _una_vez(raiz, entorno, CURL_CODIGO=codigo)
    assert not marca.exists()


def test_el_tope_de_reinicios_por_hora_evita_un_bucle_de_reinicios(proyecto):
    raiz, entorno, marca = proyecto
    extra = {"CURL_CODIGO": "503", "LAPLACE_VIGILANTE_REINICIOS_HORA": "1"}
    for _ in range(6):
        _una_vez(raiz, entorno, **extra)
    assert marca.read_text(encoding="utf-8").count("reinicio") == 1, "el segundo reinicio de la hora no debe ocurrir"
    assert "SIN_REINICIO tope_por_hora=1" in (raiz / "backend" / "logs" / "vigilante.log").read_text(encoding="utf-8")


def test_tras_un_reinicio_la_gracia_no_cuenta_fallos(proyecto):
    raiz, entorno, marca = proyecto
    extra = {"CURL_CODIGO": "503", "LAPLACE_VIGILANTE_GRACIA": "600"}
    for _ in range(3):
        _una_vez(raiz, entorno, **extra)
    assert marca.read_text(encoding="utf-8").count("reinicio") == 1
    for _ in range(5):
        _una_vez(raiz, entorno, **extra)
    assert marca.read_text(encoding="utf-8").count("reinicio") == 1, "durante la gracia el servicio todavía está arrancando"


def test_rotar_vacia_el_registro_grande_conserva_dos_generaciones_y_no_toca_el_csv(proyecto):
    raiz, entorno, _ = proyecto
    logs = raiz / "backend" / "logs"
    logs.mkdir(parents=True)
    (logs / "backend.out.log").write_bytes(b"x" * (2 * 1024 * 1024))
    (logs / "vigilante.csv").write_text("ts_utc\n" + "a\n" * 10, encoding="utf-8")
    for veces in (1, 2, 3):
        r = _bash_correr(raiz, entorno, "termux/vigilar.sh", "rotar", LAPLACE_LOG_MAX_MB="1")
        assert r.returncode == 0, r.stderr
        assert (logs / "backend.out.log").stat().st_size == 0
        (logs / "backend.out.log").write_bytes(b"y" * (2 * 1024 * 1024))
    assert (logs / "backend.out.log.1").exists() and (logs / "backend.out.log.2").exists()
    assert not (logs / "backend.out.log.3").exists(), "solo dos generaciones"
    assert (logs / "vigilante.csv").read_text(encoding="utf-8").count("\n") == 11, "el CSV del informe del mes no se rota"


def test_iniciar_y_detener_el_vigilante_en_segundo_plano(proyecto):
    raiz, entorno, _ = proyecto
    extra = {"LAPLACE_VIGILANTE_INTERVALO": "1"}
    r = _bash_correr(raiz, entorno, "termux/vigilar.sh", "iniciar", **extra)
    assert r.returncode == 0, r.stdout + r.stderr
    try:
        for _ in range(40):
            if (raiz / "backend" / "logs" / "vigilante.csv").exists() and len(_filas(raiz)) >= 3:
                break
            time.sleep(0.25)
        assert len(_filas(raiz)) >= 3, "el vigilante debería haber anotado varias vueltas"
        assert "corre" in _bash_correr(raiz, entorno, "termux/vigilar.sh", "estado", **extra).stdout
    finally:
        _bash_correr(raiz, entorno, "termux/vigilar.sh", "detener", **extra)
    assert not (raiz / "runtime" / "pids" / "vigilante.pid").exists()


def test_el_arranque_automatico_se_instala_quita_y_apunta_al_proyecto(proyecto, tmp_path):
    raiz, entorno, _ = proyecto
    arranque = tmp_path / "boot"
    extra = {"LAPLACE_BOOT_DIR": arranque.as_posix(), "LAPLACE_ARRANQUE_ESPERA": "5"}
    r = _bash_correr(raiz, entorno, "termux/instalar-arranque.sh", "instalar", **extra)
    assert r.returncode == 0, r.stdout + r.stderr
    texto = (arranque / "laplace.sh").read_text(encoding="utf-8")
    assert "termux-wake-lock" in texto and "sleep 5" in texto
    assert "bash termux/iniciar.sh" in texto and "bash termux/vigilar.sh iniciar" in texto
    assert raiz.as_posix() in texto or raiz.name in texto
    assert "instalado" in _bash_correr(raiz, entorno, "termux/instalar-arranque.sh", "estado", **extra).stdout
    _bash_correr(raiz, entorno, "termux/instalar-arranque.sh", "quitar", **extra)
    assert not (arranque / "laplace.sh").exists()


def test_el_prevuelo_falla_sin_configuracion_y_nunca_imprime_una_clave(proyecto):
    raiz, entorno, _ = proyecto
    r = _bash_correr(raiz, entorno, "termux/prevuelo.sh", LAPLACE_PREVUELO_SIN_RED="1")
    assert r.returncode == 1 and "FALLO" in r.stdout and "No existe .env" in r.stdout
    (raiz / ".env").write_text("TELEGRAM_BOT_TOKEN=valor-secreto-123\nGROQ_API_KEY=otra-clave-456\n", encoding="utf-8")
    r = _bash_correr(raiz, entorno, "termux/prevuelo.sh", LAPLACE_PREVUELO_SIN_RED="1")
    salida = r.stdout + r.stderr
    assert "valor-secreto-123" not in salida and "otra-clave-456" not in salida
    assert "TELEGRAM_BOT_TOKEN definida" in salida and "clave(s) de IA definida(s)" in salida
    assert r.returncode == 1, "sin Python del runtime sigue habiendo un FALLO"
