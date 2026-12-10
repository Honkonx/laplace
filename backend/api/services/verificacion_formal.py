"""Revisión de las propiedades que `formal/` demuestra, sobre las predicciones reales de un informe.

Usa el binario `laplace_check` (Lean) si existe y, si no, la misma comprobación en Python: nada exige el binario para funcionar. Responde qué motor corrió.
Reglas (iguales a `formal/Verificador.lean`): cada probabilidad en [0,1], las tres suman 1 (± 1e-3) y toda cuota decimal es mayor que 1.
No decide nada del pronóstico: solo informa incumplimientos.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
TOLERANCIA = 1e-3
TIEMPO_MAXIMO_S = 20
_CUOTAS = ("cuota_local", "cuota_empate", "cuota_visit")


def localizar_binario() -> Path | None:
    """`LAPLACE_CHECK` (variable de entorno) o el que construye `lake build` en `formal/`; None si no hay."""
    candidatos = [os.environ.get("LAPLACE_CHECK", "")]
    candidatos += [str(RAIZ / "formal" / ".lake" / "build" / "bin" / n) for n in ("laplace_check.exe", "laplace_check")]
    return next((Path(c) for c in candidatos if c and Path(c).is_file()), None)


def _numero(x: object) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def revisar_en_python(predicciones: list[dict]) -> list[dict]:
    fallos: list[dict] = []
    for i, p in enumerate(predicciones):
        ident = str(p.get("id", f"#{i}"))
        a, b, c = (_numero(p.get(k)) for k in ("p_local", "p_empate", "p_visit"))
        if None not in (a, b, c):
            if any(x != x or x < 0 or x > 1 for x in (a, b, c)):
                fallos.append({"id": ident, "regla": "probabilidad_en_0_1", "detalle": f"{a} {b} {c}"})
            if abs(a + b + c - 1) > TOLERANCIA:
                fallos.append({"id": ident, "regla": "suma_uno", "detalle": f"suma={a + b + c:.6f}"})
        for k in _CUOTAS:
            v = _numero(p.get(k))
            if v is not None and (v != v or v <= 1):
                fallos.append({"id": ident, "regla": "cuota_mayor_que_1", "detalle": f"{k}={v:.6f}"})
    return fallos


def _revisar_con_binario(binario: Path, predicciones: list[dict]) -> list[dict] | None:
    """Incumplimientos según Lean; None si el binario no pudo correr (el llamador recurre a Python)."""
    with tempfile.TemporaryDirectory(prefix="laplace-check-") as carpeta:
        ruta = Path(carpeta) / "predicciones.json"
        ruta.write_text(json.dumps({"predicciones": predicciones}), encoding="utf-8")
        try:
            r = subprocess.run([str(binario), str(ruta)], capture_output=True, text=True, timeout=TIEMPO_MAXIMO_S, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
    if r.returncode not in (0, 1):
        return None
    fallos = []
    for linea in r.stdout.splitlines()[1:]:
        if linea.startswith("  [") and "]" in linea:
            regla, resto = linea[3:].split("]", 1)
            ident, _, detalle = resto.strip().partition(": ")
            fallos.append({"id": ident, "regla": regla, "detalle": detalle})
    return fallos


def revisar(predicciones: list[dict]) -> dict:
    """{"motor": "lean"|"python", "revisadas": n, "incumplimientos": [...]}."""
    binario = localizar_binario()
    fallos = _revisar_con_binario(binario, predicciones) if binario else None
    motor = "lean"
    if fallos is None:
        motor, fallos = "python", revisar_en_python(predicciones)
    return {"motor": motor, "revisadas": len(predicciones), "incumplimientos": fallos}
