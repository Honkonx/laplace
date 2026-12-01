"""services/informe_diario.py — la evaluación de fin de día: quién acertó más y en qué se diferencian el modelo, el bot y las referencias.

Para un día (fecha del partido en Chile) junta lo que cada fuente pronosticó ANTES de cada partido y lo califica con el resultado ya verificado:
- por fuente: partidos cubiertos y cerrados, aciertos del ganador (con su intervalo de Wilson), log loss y RPS cuando hay probabilidades, y los goles («más de 2,5», error y sesgo del total);
- contra dos referencias del propio día: «siempre local» y la tasa base (frecuencias del día: favorable a la base, así que superarla no es poco);
- acuerdos y desacuerdos entre pares de fuentes: cuántas veces coinciden y, cuando difieren, quién acierta;
- por liga y los partidos todavía sin resultado (los nocturnos se completan al recalcular al día siguiente).
Fuentes: el módulo histórico, el modelo propio, el ensamble, el consenso del bot (`analisis_comparativo`), el pronóstico simple de la IA por API y las referencias de API-Football y BSD (estas dos últimas
y la IA son solo referencia y nunca pesan en el consenso). No hay causalidad ni promoción: una muestra de un día no decide nada y el informe lo dice con su n.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from types import SimpleNamespace

from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.api.models.partidos import PartidoDia
from backend.api.models.predicciones import AnalisisComparativo, PronosticoExperimental
from backend.api.services.calificacion_goles import resumen_goles
from backend.api.services.conocimiento_referencia import normalizar
from backend.api.services.transparencia import wilson

FUENTES: tuple[tuple[str, str], ...] = (
    ("dixon_coles_historico", "Módulo histórico (Dixon-Coles)"),
    ("laplace_modelo", "Modelo propio Laplace"),
    ("laplace_dc_ensamble", "Ensamble Laplace + Dixon-Coles"),
    ("consenso_bot", "Consenso del bot"),
    ("ia_simple", "Pronóstico simple API (IA, referencia)"),
    ("api_football_prediction", "API-Football (referencia)"),
    ("bsd_catboost", "BSD CatBoost (referencia)"),
)
NOMBRES = dict(FUENTES)
PARES = (("laplace_modelo", "dixon_coles_historico"), ("laplace_modelo", "consenso_bot"), ("dixon_coles_historico", "consenso_bot"), ("laplace_modelo", "ia_simple"),
         ("consenso_bot", "ia_simple"), ("laplace_modelo", "api_football_prediction"))
INDICE = {"local": 0, "empate": 1, "visitante": 2}
MIN_LECTURA = 50


def _resultado(gl: int, gv: int) -> str:
    return "local" if gl > gv else "visitante" if gv > gl else "empate"


def _normalizar_pick(texto: str | None, local: str | None = None, visitante: str | None = None) -> str | None:
    t = (texto or "").strip().casefold()
    if t in INDICE:
        return t
    if local and t == local.strip().casefold():
        return "local"
    if visitante and t == visitante.strip().casefold():
        return "visitante"
    return None


def _perdidas(probs: tuple[float, float, float], resultado: str) -> tuple[float, float]:
    """(log loss, RPS) de unas probabilidades 1X2 frente al resultado."""
    k = INDICE[resultado]
    ll = -math.log(max(probs[k], 1e-12))
    acumulada = (probs[0], probs[0] + probs[1])
    real = (1.0 if k == 0 else 0.0, 1.0 if k <= 1 else 0.0)
    return ll, 0.5 * sum((a - r) ** 2 for a, r in zip(acumulada, real))


def _dia(fecha: str, desplazamiento: int) -> str:
    return (date.fromisoformat(fecha) + timedelta(days=desplazamiento)).isoformat()


def _recoger(db: Session, fecha: str) -> tuple[dict, dict, dict]:
    """(`pick` por fuente y partido, resultados por partido, datos del partido). Solo lo registrado antes del inicio (el laboratorio ya lo exige al guardar)."""
    filas = db.query(PronosticoExperimental).filter(PronosticoExperimental.fecha_partido == fecha, PronosticoExperimental.experimento_codigo.in_([c for c, _ in FUENTES])).order_by(PronosticoExperimental.id).all()
    por_fuente: dict[str, dict[str, SimpleNamespace]] = {c: {} for c, _ in FUENTES}
    resultados: dict[str, tuple[int, int]] = {}
    partidos: dict[str, dict] = {}
    for f in filas:
        pick = _normalizar_pick(f.pick, f.local, f.visitante)
        if pick is None and None not in (f.prob_local, f.prob_empate, f.prob_visitante):
            pick = ("local", "empate", "visitante")[max(range(3), key=lambda i: (f.prob_local, f.prob_empate, f.prob_visitante)[i])]
        probs = (f.prob_local, f.prob_empate, f.prob_visitante) if None not in (f.prob_local, f.prob_empate, f.prob_visitante) else None
        por_fuente[f.experimento_codigo].setdefault(f.partido_id, SimpleNamespace(pick=pick, probs=probs, fila=f))
        partidos.setdefault(f.partido_id, {"local": f.local, "visitante": f.visitante, "liga": f.liga or "Sin liga"})
        if f.goles_local_real is not None and f.goles_visitante_real is not None:
            resultados[f.partido_id] = (f.goles_local_real, f.goles_visitante_real)
    if partidos:
        # `fecha` del análisis es el día en que se hizo, no el del partido: ventana de ±2 días. El análisis del bot usa el id del partido de su fuente (LiveScore) y el laboratorio el de la agenda: se cruza por id y, si no coincide, por la fecha y los nombres (ensayo 2026-11-24: 1 de 36 por id).
        por_nombres = {(normalizar(i["local"]), normalizar(i["visitante"])): pid for pid, i in partidos.items()}
        for a in db.query(AnalisisComparativo).filter(or_(AnalisisComparativo.partido_id.in_(list(partidos)), AnalisisComparativo.fecha.between(_dia(fecha, -2), _dia(fecha, 2)))).order_by(AnalisisComparativo.id).all():
            pid = a.partido_id if a.partido_id in partidos else por_nombres.get((normalizar(a.local), normalizar(a.visitante)))
            if pid is None:
                continue
            pick = _normalizar_pick(a.pick_final, partidos[pid]["local"], partidos[pid]["visitante"])
            if pick:
                por_fuente["consenso_bot"].setdefault(pid, SimpleNamespace(pick=pick, probs=None, fila=None))
    return por_fuente, resultados, partidos


def _resumen_fuente(casos: dict[str, SimpleNamespace], resultados: dict[str, tuple[int, int]], cubiertos: int) -> dict | None:
    cerrados = [(pid, c) for pid, c in casos.items() if pid in resultados and c.pick]
    if not cubiertos:
        return None
    aciertos = sum(1 for pid, c in cerrados if c.pick == _resultado(*resultados[pid]))
    con_probs = [(c.probs, _resultado(*resultados[pid])) for pid, c in cerrados if c.probs]
    perdidas = [_perdidas(p, r) for p, r in con_probs]
    n = len(cerrados)
    filas_goles = [c.fila for pid, c in cerrados if c.fila is not None and c.fila.goles_local_esperados is not None]
    return {"cubiertos": cubiertos, "cerrados": n, "pendientes": cubiertos - n, "aciertos": aciertos, "acierto": round(aciertos / n, 4) if n else None,
            "ic95_acierto": wilson(aciertos, n), "n_probabilidades": len(perdidas),
            "log_loss": round(sum(p[0] for p in perdidas) / len(perdidas), 4) if perdidas else None,
            "rps": round(sum(p[1] for p in perdidas) / len(perdidas), 4) if perdidas else None, "goles": resumen_goles(filas_goles)}


def _pares(por_fuente: dict, resultados: dict) -> list[dict]:
    salida = []
    for a, b in PARES:
        comunes = [pid for pid in por_fuente[a] if pid in por_fuente[b] and pid in resultados and por_fuente[a][pid].pick and por_fuente[b][pid].pick]
        if not comunes:
            continue
        coinciden = sum(1 for pid in comunes if por_fuente[a][pid].pick == por_fuente[b][pid].pick)
        difieren = [pid for pid in comunes if por_fuente[a][pid].pick != por_fuente[b][pid].pick]
        real = {pid: _resultado(*resultados[pid]) for pid in difieren}
        salida.append({"a": a, "b": b, "en_comun": len(comunes), "coinciden": coinciden, "difieren": len(difieren),
                       "acierta_a": sum(1 for pid in difieren if por_fuente[a][pid].pick == real[pid]), "acierta_b": sum(1 for pid in difieren if por_fuente[b][pid].pick == real[pid]),
                       "ninguno": sum(1 for pid in difieren if por_fuente[a][pid].pick != real[pid] and por_fuente[b][pid].pick != real[pid])})
    return salida


def _por_liga(por_fuente: dict, resultados: dict, partidos: dict) -> list[dict]:
    ligas: dict[str, dict] = {}
    for pid, (gl, gv) in resultados.items():
        liga = partidos.get(pid, {}).get("liga", "Sin liga")
        d = ligas.setdefault(liga, {"liga": liga, "cerrados": 0, "aciertos": {}})
        d["cerrados"] += 1
        for codigo, _ in FUENTES:
            c = por_fuente[codigo].get(pid)
            if c and c.pick:
                d["aciertos"][codigo] = d["aciertos"].get(codigo, 0) + int(c.pick == _resultado(gl, gv))
    return sorted(ligas.values(), key=lambda d: (-d["cerrados"], d["liga"]))[:12]


def generar(db: Session, fecha: str) -> dict:
    """El informe del día `fecha` (AAAA-MM-DD, fecha del partido en Chile). Siempre devuelve un diccionario, también sin datos."""
    por_fuente, resultados, partidos = _recoger(db, fecha)
    cerrados_dia = list(resultados)
    del_dia = db.query(PartidoDia.match_id).filter(PartidoDia.fecha == fecha).count()          # la agenda del día: contra qué se mide qué tanto cubrió cada fuente
    fuentes = {}
    for codigo, nombre in FUENTES:
        r = _resumen_fuente(por_fuente[codigo], resultados, len(por_fuente[codigo]))
        if r:
            fuentes[codigo] = {"nombre": nombre, **r, "cobertura": round(r["cubiertos"] / del_dia, 4) if del_dia else None}
    n = len(cerrados_dia)
    reales = [_resultado(*resultados[p]) for p in cerrados_dia]
    base = [(reales.count(k) / n) if n else 0 for k in ("local", "empate", "visitante")]
    ll_base = round(sum(-math.log(max(base[INDICE[r]], 1e-12)) for r in reales) / n, 4) if n else None
    referencias = {"partidos_cerrados": n, "siempre_local": reales.count("local"), "tasa_base": {k: round(base[i], 4) for i, k in enumerate(("local", "empate", "visitante"))}, "log_loss_tasa_base": ll_base}
    lectura = ("Sin partidos cerrados todavía: nada que comparar." if n == 0
               else f"Con {n} partido(s) cerrado(s) no se concluye cuál fuente es mejor: una lectura exploratoria pide {MIN_LECTURA} y promover algo, 200." if n < MIN_LECTURA
               else "Muestra suficiente para una lectura exploratoria; promover algo sigue pidiendo 200 partidos y la comparación contra el mercado.")
    return {"fecha": fecha, "partidos_del_dia": del_dia, "partidos_con_pronostico": len(partidos), "partidos_cerrados": n, "partidos_pendientes": len(partidos) - n, "fuentes": fuentes, "referencias": referencias,
            "acuerdos": _pares(por_fuente, resultados), "por_liga": _por_liga(por_fuente, resultados, partidos), "lectura": lectura}


def texto(informe: dict) -> str:
    """El informe en pocas líneas para Telegram (nada de párrafos: `nada-de-textos-largos-explicando.md`)."""
    if not informe["partidos_con_pronostico"]:
        return f"Informe del {informe['fecha']}: no hubo pronósticos guardados para ese día."
    lineas = [f"Informe del {informe['fecha']}: {informe['partidos_cerrados']} partidos cerrados de {informe['partidos_con_pronostico']} ({informe['partidos_pendientes']} pendientes)."]
    ref = informe["referencias"]
    if ref["partidos_cerrados"]:
        lineas.append(f"Siempre local: {ref['siempre_local']}/{ref['partidos_cerrados']}; tasa base del día, log loss {ref['log_loss_tasa_base']}.")
    orden = sorted(informe["fuentes"].items(), key=lambda kv: (-(kv[1]["acierto"] or 0), kv[0]))
    for codigo, f in orden:
        if not f["cerrados"]:
            lineas.append(f"• {f['nombre']}: {f['cubiertos']} pronosticados, ninguno cerrado.")
            continue
        ll = f" · log loss {f['log_loss']}" if f["log_loss"] is not None else ""
        cob = f" (pronosticó {f['cubiertos']} de {informe['partidos_del_dia']} partidos del día)" if informe.get("partidos_del_dia") else ""
        lineas.append(f"• {f['nombre']}: {f['aciertos']}/{f['cerrados']} acertó el ganador{ll}{cob}.")
    for p in informe["acuerdos"]:
        if p["difieren"]:
            lineas.append(f"Difieren {NOMBRES[p['a']]} y {NOMBRES[p['b']]} en {p['difieren']} de {p['en_comun']}: acertó el primero {p['acierta_a']}, el segundo {p['acierta_b']}, ninguno {p['ninguno']}.")
    lineas.append(informe["lectura"])
    return "\n".join(lineas)
