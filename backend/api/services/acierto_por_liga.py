"""services/acierto_por_liga.py — acierto por liga y calibración del modelo, con su n y su intervalo, públicos y agregados (plan B, UI-6).

Dos orígenes que nunca se mezclan y siempre se rotulan:
- **en vivo**: los pronósticos que el sistema guardó ANTES del partido (`pronosticos_experimentales`, variante principal) y ya tienen resultado real;
- **histórico, prueba desde 2023-07**: la medición fuera de muestra de `backend/scripts/medir_acierto_por_liga.py` (archivo local, no se publica con el código).
Nunca devuelve partidos sueltos. Si no hay datos lo dice con el motivo, no inventa una cifra; con menos de `MIN_CASOS` casos marca `confiable: false`.
"""
from __future__ import annotations

import json
import logging
import math
from pathlib import Path

from sqlalchemy.orm import Session

from backend.api.core.horario import a_texto_utc, fecha_chile
from backend.api.core.tiempo import utc_ahora
from backend.api.models.predicciones import PronosticoExperimental
from backend.api.services import informe_semanal as inf
from backend.api.services.transparencia import wilson

log = logging.getLogger("laplace.acierto_por_liga")
RAIZ = Path(__file__).resolve().parents[3]
RUTA_HISTORICO = RAIZ / "backend" / "data" / "resultados" / "acierto_por_liga_historico.json"
ORIGEN_EN_VIVO = "en vivo"
MIN_CASOS = 30
CLASES = ("H", "D", "A")
TRAMOS = [(0.30, 0.40), (0.40, 0.50), (0.50, 0.60), (0.60, 0.70), (0.70, 1.01)]
Caso = tuple[tuple[float, float, float], str]


def _ic_media(valores: list[float]) -> list[float] | None:
    n = len(valores)
    if n < 2:
        return None
    m = sum(valores) / n
    ee = (sum((x - m) ** 2 for x in valores) / (n - 1)) ** 0.5 / math.sqrt(n)
    return [round(m - 1.96 * ee, 5), round(m + 1.96 * ee, 5)]


def resumir_liga(casos: list[Caso]) -> dict:
    """n, acierto con su intervalo de Wilson y log loss con su intervalo normal."""
    n = len(casos)
    aciertos = sum(1 for p, y in casos if CLASES[max(range(3), key=lambda i: p[i])] == y)
    perdidas = [-math.log(max(p[CLASES.index(y)], 1e-9)) for p, y in casos]
    return {"n": n, "acierto": round(aciertos / n, 4), "ic95_acierto": wilson(aciertos, n),
            "log_loss": round(sum(perdidas) / n, 5), "ic95_log_loss": _ic_media(perdidas)}


def calibracion_de(casos: list[Caso]) -> list[dict]:
    """Por tramo de la probabilidad de la opción más probable: n, lo que el modelo dijo (media) y lo que ocurrió, con el intervalo de Wilson de esto último."""
    filas = []
    for bajo, alto in TRAMOS:
        dentro = [(max(p), CLASES[max(range(3), key=lambda i: p[i])] == y) for p, y in casos if bajo <= max(p) < alto]
        if not dentro:
            continue
        n = len(dentro)
        aciertos = sum(1 for _, ok in dentro if ok)
        filas.append({"tramo": f"{round(bajo * 100)}-{min(round(alto * 100), 100)} %", "n": n, "predicho": round(sum(p for p, _ in dentro) / n, 4),
                      "real": round(aciertos / n, 4), "ic95_real": wilson(aciertos, n)})
    return filas


def _casos_en_vivo(db: Session) -> dict[str, list[Caso]]:
    por_liga: dict[str, list[Caso]] = {}
    for f in db.query(PronosticoExperimental).filter(PronosticoExperimental.variante == inf.VARIANTE_PRINCIPAL).all():
        if f.goles_local_real is None or f.goles_visitante_real is None or None in (f.prob_local, f.prob_empate, f.prob_visitante):
            continue
        y = "H" if f.goles_local_real > f.goles_visitante_real else "A" if f.goles_visitante_real > f.goles_local_real else "D"
        por_liga.setdefault((f.liga or "Sin liga").strip() or "Sin liga", []).append(((f.prob_local, f.prob_empate, f.prob_visitante), y))
    return por_liga


def _historico() -> dict | None:
    try:
        return json.loads(RUTA_HISTORICO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _sin_datos(origen: str, motivo: str) -> dict:
    return {"origen": origen, "disponible": False, "motivo": motivo}


def conteos_en_vivo(db: Session) -> dict[str, int]:
    """Pronósticos en vivo ya verificados por nombre de liga (una sola consulta agrupada)."""
    from sqlalchemy import func

    filas = (db.query(PronosticoExperimental.liga, func.count()).filter(
        PronosticoExperimental.variante == inf.VARIANTE_PRINCIPAL, PronosticoExperimental.goles_local_real.isnot(None), PronosticoExperimental.goles_visitante_real.isnot(None),
        PronosticoExperimental.prob_local.isnot(None), PronosticoExperimental.prob_empate.isnot(None), PronosticoExperimental.prob_visitante.isnot(None)).group_by(PronosticoExperimental.liga).all())
    return {((liga or "Sin liga").strip() or "Sin liga"): n for liga, n in filas}


def muestra_de_liga(nombre: str, pais: str | None, *, hist: dict | None, en_vivo: dict[str, int], codigo) -> dict | None:
    """Cuántos pronósticos verificados respaldan al modelo en una liga: la medición histórica (por código de liga, que resuelve `codigo`) más lo verificado en vivo (por nombre).
    None si no hay ninguno: es «sin muestra», no un cero inventado."""
    cod = None
    try:
        cod = codigo(nombre, pais or "")
    except Exception as exc:  # noqa: BLE001 — un resolvedor que falla no debe romper el catálogo: la liga queda sin muestra histórica, pero se deja constancia
        log.warning("no se pudo resolver la liga %r para su muestra: %s", nombre, exc)
        cod = None
    historico = int(((hist or {}).get(cod) or {}).get("n", 0)) if cod else 0
    vivo = int(en_vivo.get((nombre or "").strip(), 0))
    return None if historico + vivo <= 0 else {"n": historico + vivo, "historico": historico, "en_vivo": vivo}


def muestras_para(db: Session, ligas: list[tuple[str, str | None]]) -> dict[tuple[str, str | None], dict | None]:
    """La muestra de cada (nombre, país) del catálogo, con una sola lectura de la medición histórica y una consulta agrupada."""
    from backend.api.services.colector_resultados import codigo_de_liga_con_modelo

    hist = ((_historico() or {}).get("por_liga")) or {}
    vivo = conteos_en_vivo(db)
    return {(n, p): muestra_de_liga(n, p, hist=hist, en_vivo=vivo, codigo=codigo_de_liga_con_modelo) for n, p in ligas}


def por_liga(db: Session) -> dict:
    vivo = _casos_en_vivo(db)
    n_vivo = sum(len(v) for v in vivo.values())
    if n_vivo == 0:
        en_vivo = _sin_datos(ORIGEN_EN_VIVO, "Todavía no hay pronósticos guardados antes del partido que ya tengan resultado")
    else:
        ligas = [{"liga": liga, **resumir_liga(c), "confiable": len(c) >= MIN_CASOS} for liga, c in sorted(vivo.items(), key=lambda kv: -len(kv[1]))]
        en_vivo = {"origen": ORIGEN_EN_VIVO, "disponible": True, "n": n_vivo, "minimo_confiable": MIN_CASOS, "ligas": ligas}
    h = _historico()
    if not h or not h.get("por_liga"):
        historico = _sin_datos("histórico, prueba desde 2023-07", "La medición histórica no está en esta instalación: se genera con backend/scripts/medir_acierto_por_liga.py")
    else:
        historico = {"origen": h["origen"], "disponible": True, "n": h["n_prueba"], "minimo_confiable": MIN_CASOS, "global": h["global"],
                     "ligas": [{"liga": liga, **v, "confiable": v["n"] >= MIN_CASOS} for liga, v in sorted(h["por_liga"].items(), key=lambda kv: -kv[1]["n"])]}
    return {"en_vivo": en_vivo, "historico": historico,
            "lectura": "El acierto es la frecuencia con que la opción más probable fue la correcta; es una estimación con su intervalo, no una promesa."}


MAX_DIAS_POR_DIA = 120


def suavizar_serie(dias: list[dict], ventana: int = 7) -> list[dict]:
    """Acierto móvil de los últimos `ventana` días naturales (hasta cada fecha con datos), con su intervalo de Wilson.

    Se suman aciertos y casos de la ventana (no se promedian las tasas diarias): un día con 1 partido pesa 1, no igual que uno con 30.
    Es una lectura para informes; no entra al pronóstico."""
    from datetime import date, timedelta

    salida = []
    for fila in dias:
        fin = date.fromisoformat(fila["fecha"])
        inicio = (fin - timedelta(days=ventana - 1)).isoformat()
        n = sum(d["n"] for d in dias if inicio <= d["fecha"] <= fila["fecha"])
        a = sum(d["aciertos"] for d in dias if inicio <= d["fecha"] <= fila["fecha"])
        salida.append({"fecha": fila["fecha"], "n": n, "aciertos": a, "acierto": round(a / n, 4) if n else None, "intervalo_95": wilson(a, n)})
    return salida


def por_dia(db: Session, dias: int = 30, hoy: str | None = None) -> dict:
    """Aciertos por día del partido (en vivo): n y aciertos de la opción más probable, solo conteos agregados, sin partidos sueltos ni equipos. Alimenta el calendario de Estadísticas.
    `hoy` (AAAA-MM-DD) permite repetir el pasado en pruebas; la ventana se acota a 1..120 días."""
    from datetime import date, timedelta

    dias = max(1, min(int(dias), MAX_DIAS_POR_DIA))
    fin = date.fromisoformat(hoy) if hoy else date.fromisoformat(fecha_chile(a_texto_utc(utc_ahora())))   # el día es el de Chile, no el de la zona de la máquina
    desde = (fin - timedelta(days=dias - 1)).isoformat()
    cuenta: dict[str, list[int]] = {}
    for f in db.query(PronosticoExperimental).filter(PronosticoExperimental.variante == inf.VARIANTE_PRINCIPAL, PronosticoExperimental.fecha_partido >= desde,
                                                     PronosticoExperimental.fecha_partido <= fin.isoformat()).all():
        if f.goles_local_real is None or f.goles_visitante_real is None or None in (f.prob_local, f.prob_empate, f.prob_visitante):
            continue
        y = "H" if f.goles_local_real > f.goles_visitante_real else "A" if f.goles_visitante_real > f.goles_local_real else "D"
        p = (f.prob_local, f.prob_empate, f.prob_visitante)
        fila = cuenta.setdefault(f.fecha_partido, [0, 0])
        fila[0] += 1
        fila[1] += 1 if CLASES[max(range(3), key=lambda i: p[i])] == y else 0
    lista = [{"fecha": d, "n": n, "aciertos": a} for d, (n, a) in sorted(cuenta.items())]
    base = {"origen": ORIGEN_EN_VIVO, "ventana_dias": dias, "desde": desde, "hasta": fin.isoformat(), "dias": lista}
    if not lista:
        return {**base, "disponible": False, "motivo": "Todavía no hay pronósticos guardados antes del partido que ya tengan resultado en esta ventana"}
    return {**base, "disponible": True, "suavizado_7d": suavizar_serie(lista), "lectura": "Cada día muestra los aciertos de la opción más probable sobre los pronósticos verificados de ese día; con pocos partidos un día no es una tendencia."}


def calibracion(db: Session) -> dict:
    todos = [c for v in _casos_en_vivo(db).values() for c in v]
    if len(todos) < MIN_CASOS:
        en_vivo = _sin_datos(ORIGEN_EN_VIVO, f"Hay {len(todos)} pronósticos con resultado; hacen falta al menos {MIN_CASOS} para mostrar la calibración")
    else:
        en_vivo = {"origen": ORIGEN_EN_VIVO, "disponible": True, "n": len(todos), "tramos": calibracion_de(todos)}
    h = _historico()
    if not h or not h.get("calibracion"):
        historico = _sin_datos("histórico, prueba desde 2023-07", "La medición histórica no está en esta instalación: se genera con backend/scripts/medir_acierto_por_liga.py")
    else:
        historico = {"origen": h["origen"], "disponible": True, "n": h["n_prueba"], "tramos": h["calibracion"]}
    return {"en_vivo": en_vivo, "historico": historico,
            "lectura": "Calibrado = en cada tramo, lo que el modelo dijo (predicho) se parece a lo que ocurrió (real); el intervalo muestra cuánto confiar en el valor real. Es una estimación."}
