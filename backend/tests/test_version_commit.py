"""`/health` dice qué commit corre: variable de entorno, `commit.txt` de la copia o `git` (AUT-28). Una copia sin `.git` ni archivo dice «desconocido», nunca falla."""
from __future__ import annotations

from backend.api.core import version_commit as vc


def test_el_archivo_de_la_copia_manda_cuando_no_hay_git(tmp_path, monkeypatch):
    monkeypatch.delenv("LAPLACE_COMMIT", raising=False)
    (tmp_path / "commit.txt").write_text("1594537\n", encoding="utf-8")
    assert vc.commit_corto(tmp_path) == "1594537"


def test_la_variable_de_entorno_tiene_prioridad(tmp_path, monkeypatch):
    (tmp_path / "commit.txt").write_text("1594537", encoding="utf-8")
    monkeypatch.setenv("LAPLACE_COMMIT", "abcdef1")
    assert vc.commit_corto(tmp_path) == "abcdef1"


def test_sin_git_ni_archivo_ni_variable_dice_desconocido(tmp_path, monkeypatch):
    monkeypatch.delenv("LAPLACE_COMMIT", raising=False)
    assert vc.commit_corto(tmp_path) == "desconocido"


def test_un_contenido_raro_no_se_acepta_ni_se_muestra(tmp_path, monkeypatch):
    monkeypatch.delenv("LAPLACE_COMMIT", raising=False)
    (tmp_path / "commit.txt").write_text("<script>alert(1)</script>", encoding="utf-8")
    assert vc.commit_corto(tmp_path) == "desconocido"


def test_en_el_repositorio_de_desarrollo_coincide_con_git(monkeypatch):
    import subprocess

    monkeypatch.delenv("LAPLACE_COMMIT", raising=False)
    esperado = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=vc.RAIZ, capture_output=True, text=True, check=False).stdout.strip()
    if not esperado or not (vc.RAIZ / ".git").exists() or (vc.RAIZ / "commit.txt").exists():
        return   # copia exportada: sin git no hay nada que comparar
    assert vc.commit_corto() == esperado


def test_el_health_incluye_el_commit(monkeypatch):
    from fastapi.testclient import TestClient

    from backend.api.main import app

    monkeypatch.setenv("LAPLACE_COMMIT", "abc1234")
    cuerpo = TestClient(app).get("/health").json()
    assert cuerpo["commit"] == "abc1234" and cuerpo["status"] == "ok"


def test_git_se_consulta_una_sola_vez_por_proceso_aunque_se_pida_el_commit_muchas_veces(tmp_path, monkeypatch):
    """`/health` se llama muy seguido: lanzar `git` en cada llamada lo hacía lento (falló `test_health_barato` en la suite del 2026-11-24)."""
    (tmp_path / ".git").mkdir()
    monkeypatch.delenv("LAPLACE_COMMIT", raising=False)
    vc._GIT.clear()
    llamadas = []

    def falso(*a, **k):
        llamadas.append(1)
        return type("R", (), {"stdout": "abc1234"})()

    monkeypatch.setattr(vc.subprocess, "run", falso)
    assert [vc.commit_corto(tmp_path) for _ in range(50)] == ["abc1234"] * 50 and len(llamadas) == 1
    vc._GIT.clear()
