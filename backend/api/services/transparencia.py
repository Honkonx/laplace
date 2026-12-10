"""services/transparencia.py — métricas públicas con intervalo (MD-12), curva riesgo-cobertura (MD-17) y rango plausible conforme (MD-7).

Todo sale de los pronósticos del modelo propio que ya tienen resultado real (`pronosticos_experimentales`, variante `laplace_modelo`), cada uno guardado ANTES del partido. Honestidad sobre cifras:
- Un número sin intervalo no se publica; con pocos casos el intervalo es ancho y se dice.
- La comparación con las cuotas del mercado sale solo con al menos `MIN_CASOS_MERCADO` casos con cuotas guardadas junto al pronóstico; si no, se dice «no disponible» y por qué (no se inventa).
- El rango plausible conforme es una lectura en sombra: necesita casos para calibrarse y, sin ellos, devuelve «no disponible» en vez de un rango sin respaldo.
"""
from __future__ import annotations

import csv
import io
import math
import statistics

from sqlalchemy.orm import Session

from backend.api.ml import mercado as mercado_ml
from backend.api.ml.laplace import conformal
from backend.api.models.predicciones import PronosticoExperimental
from backend.api.services import informe_semanal as inf

Z95 = 1.96
FRACCIONES = (0.25, 0.5, 0.75, 1.0)
MUESTRA_MIN_CONFIABLE = 100
MUESTRA_MIN_RANGO = 30
ALFA_RANGO = 0.2   # rango del 80 %


def wilson(aciertos: int, n: int, z: float = Z95) -> list[float] | None:
    """Intervalo de Wilson para una proporción; None sin casos."""
    if n <= 0:
        return None
    p = aciertos / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    medio = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(max(0.0, centro - medio), 4), round(min(1.0, centro + medio), 4)]


def ic_media(valores: list[float]) -> list[float] | None:
    """Intervalo normal del 95 % de una media; None con menos de 5 casos."""
    if len(valores) < 5:
        return None
    media, error = statistics.fmean(valores), statistics.stdev(valores) / math.sqrt(len(valores))
    return [round(media - Z95 * error, 5), round(media + Z95 * error, 5)]


def curva_riesgo_cobertura(casos: list[tuple[tuple[float, float, float], int]]) -> list[dict]:
    """MD-17: acierto y RPS según la fracción de partidos en que se opina, empezando por los de mayor confianza. Cada caso: (probabilidades 1X2, resultado 0/1/2)."""
    if not casos:
        return []
    ordenados = sorted(casos, key=lambda c: -max(c[0]))
    salida = []
    for f in FRACCIONES:
        m = max(1, math.ceil(f * len(ordenados)))
        tomados = ordenados[:m]
        aciertos = sum(1 for p, k in tomados if max(range(3), key=lambda i: p[i]) == k)
        rps = [inf._perdidas(p, k)[1] for p, k in tomados]
        salida.append({"cobertura": f, "n": m, "confianza_minima": round(max(tomados[-1][0]), 4), "acierto": round(aciertos / m, 4),
                       "ic95_acierto": wilson(aciertos, m), "rps": round(statistics.fmean(rps), 5)})
    return salida


def rango_plausible(casos: list[tuple[tuple[float, float, float], int]], alfa: float = ALFA_RANGO) -> dict:
    """MD-7 (en sombra): predicción conforme dividida en el tiempo: la primera mitad calibra el umbral y la segunda mide la cobertura. Los casos vienen en orden cronológico."""
    n = len(casos)
    if n < MUESTRA_MIN_RANGO:
        return {"disponible": False, "nivel_nominal": round(1 - alfa, 2), "motivo": f"faltan casos para calibrarlo ({n} de {MUESTRA_MIN_RANGO})"}
    letras = conformal.CLASES
    mitad = n // 2
    puntuaciones = [conformal.puntuacion(p, letras[k]) for p, k in casos[:mitad]]
    q = conformal.umbral(puntuaciones, alfa)
    prueba = [(p, letras[k]) for p, k in casos[mitad:]]
    cobertura, tamano = conformal.cobertura_y_tamano(prueba, q)
    return {"disponible": q is not None, "nivel_nominal": round(1 - alfa, 2), "umbral": None if q is None else round(q, 4), "n_calibracion": mitad, "n_prueba": len(prueba),
            "cobertura_medida": round(cobertura, 4), "tamano_medio": round(tamano, 3), "motivo": "lectura en sombra: no cambia ningún pronóstico"}


def _casos(filas: list[PronosticoExperimental]) -> list[tuple[tuple[float, float, float], int]]:
    ordenadas = sorted(filas, key=lambda f: (f.fecha_partido, f.id))
    return [((f.prob_local, f.prob_empate, f.prob_visitante), inf._indice(f)) for f in ordenadas]


MIN_CASOS_MERCADO = 30


def comparar_con_mercado(filas: list[PronosticoExperimental]) -> dict:
    """Modelo frente a las cuotas del momento sin margen (proporcional), sobre los MISMOS partidos con cuotas guardadas y resultado real."""
    con_cuotas = [f for f in filas if None not in (f.cuota_local, f.cuota_empate, f.cuota_visitante)]
    n = len(con_cuotas)
    if n < MIN_CASOS_MERCADO:
        motivo = ("Todavía no hay pronósticos con cuotas guardadas" if n == 0
                  else f"Hay {n} partidos con cuotas guardadas; hacen falta al menos {MIN_CASOS_MERCADO} para comparar")
        return {"disponible": False, "motivo": motivo, "n_con_cuotas": n}
    modelo_ll, mercado_ll, dif = [], [], []
    for f in con_cuotas:
        k = inf._indice(f)
        pm = mercado_ml.quitar_margen_proporcional(f.cuota_local, f.cuota_empate, f.cuota_visitante)
        a = inf._perdidas((f.prob_local, f.prob_empate, f.prob_visitante), k)[0]
        b = inf._perdidas(pm, k)[0]
        modelo_ll.append(a)
        mercado_ll.append(b)
        dif.append(a - b)
    return {"disponible": True, "n_con_cuotas": n, "log_loss_modelo": round(statistics.fmean(modelo_ll), 5), "log_loss_mercado": round(statistics.fmean(mercado_ll), 5),
            "diferencia": {"valor": round(statistics.fmean(dif), 5), "ic95": ic_media(dif)},
            "lectura": "diferencia negativa = el modelo tiene menos error que las cuotas sin margen; el mercado suele ser difícil de superar"}


def calcular(db: Session) -> dict:
    """Foto pública: el número real aunque sea malo o pequeño, con su intervalo y su advertencia."""
    filas = [f for f in db.query(PronosticoExperimental).filter(PronosticoExperimental.variante == inf.VARIANTE_PRINCIPAL).all()
             if f.goles_local_real is not None and f.goles_visitante_real is not None and None not in (f.prob_local, f.prob_empate, f.prob_visitante)]
    n = len(filas)
    sello = {"modelo": inf.VARIANTE_PRINCIPAL, "n": n, "mercado": comparar_con_mercado(filas)}
    if n == 0:
        return {**sello, "confiable": False, "advertencia": "Todavía no hay pronósticos con resultado real: no hay nada que medir.", "curva_riesgo_cobertura": [], "rango_plausible": rango_plausible([])}
    primera = min((f.creado_en for f in filas if f.creado_en), default=None)
    base = inf._tasa_base(db, antes_de=str(primera)[:10] if primera else None)
    casos = _casos(filas)
    perdidas = [inf._perdidas(p, k) for p, k in casos]
    aciertos = sum(1 for p, k in casos if max(range(3), key=lambda i: p[i]) == k)
    resumen = inf._resumen_1x2(filas, base)
    return {
        **sello,
        "confiable": n >= MUESTRA_MIN_CONFIABLE,
        "advertencia": None if n >= MUESTRA_MIN_CONFIABLE else f"Muestra pequeña ({n} de {MUESTRA_MIN_CONFIABLE}): los intervalos son anchos y los valores son solo referencia.",
        "acierto": round(aciertos / n, 4), "ic95_acierto": wilson(aciertos, n),
        "log_loss": {"valor": round(statistics.fmean(x[0] for x in perdidas), 5), "ic95": ic_media([x[0] for x in perdidas])},
        "rps": {"valor": round(statistics.fmean(x[1] for x in perdidas), 5), "ic95": ic_media([x[1] for x in perdidas])},
        "brier": {"valor": round(statistics.fmean(x[2] for x in perdidas), 5), "ic95": ic_media([x[2] for x in perdidas])},
        "tasa_base": {"log_loss": resumen["log_loss_tasa_base"], "mejora": resumen["mejora_vs_tasa_base"], "ic95_mejora": resumen["ic95_mejora"],
                      "lectura": "mejora positiva = el modelo es mejor que repetir la frecuencia histórica de la liga"},
        "curva_riesgo_cobertura": curva_riesgo_cobertura(casos),
        "rango_plausible": rango_plausible(casos),
        "metodologia": "Cada pronóstico se guardó antes del partido y se compara con el resultado real. Intervalos del 95 % (Wilson para el acierto, normal para las medias).",
    }


# --- Exportación a CSV de los pronósticos ya verificados (plan D, PEND-7) ---
LIMITE_CSV = 1000
CAMPOS_CSV = ("fecha_partido", "liga", "local", "visitante", "prob_local", "prob_empate", "prob_visitante", "pick", "goles_local", "goles_visitante", "resultado", "acierto")
_ETIQUETAS_1X2 = ("Local", "Empate", "Visitante")


def _a_salvo_de_formulas(valor: object) -> str:
    """Un texto que una hoja de cálculo tomaría por fórmula (empieza con =, +, -, @ o un control) se antepone con una comilla."""
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", chr(9), chr(13)) else texto


def _fecha_iso(texto: str) -> str:
    """La fecha del partido se guarda a veces como AAAAMMDD (así la entrega LiveScore): en la hoja de cálculo sale como AAAA-MM-DD, no como un número."""
    return f"{texto[:4]}-{texto[4:6]}-{texto[6:]}" if len(texto) == 8 and texto.isdigit() else texto


def pronosticos_verificados_csv(db: Session) -> str:
    """Los últimos `LIMITE_CSV` pronósticos del modelo propio que ya tienen resultado real, uno por fila, lo más reciente primero. Solo lectura: sin cuotas y sin nada del usuario."""
    q = db.query(PronosticoExperimental).filter(
        PronosticoExperimental.variante == inf.VARIANTE_PRINCIPAL,
        PronosticoExperimental.goles_local_real.isnot(None), PronosticoExperimental.goles_visitante_real.isnot(None),
        PronosticoExperimental.prob_local.isnot(None), PronosticoExperimental.prob_empate.isnot(None), PronosticoExperimental.prob_visitante.isnot(None),
    ).order_by(PronosticoExperimental.fecha_partido.desc(), PronosticoExperimental.id.desc()).limit(LIMITE_CSV)
    salida = io.StringIO()
    escritor = csv.writer(salida)
    escritor.writerow(CAMPOS_CSV)
    for f in q.all():
        probs = (f.prob_local, f.prob_empate, f.prob_visitante)
        elegido = max(range(3), key=lambda i: probs[i])
        real = inf._indice(f)
        escritor.writerow([_fecha_iso(f.fecha_partido), _a_salvo_de_formulas(f.liga), _a_salvo_de_formulas(f.local), _a_salvo_de_formulas(f.visitante), *(round(x, 4) for x in probs),
                           _ETIQUETAS_1X2[elegido], f.goles_local_real, f.goles_visitante_real, _ETIQUETAS_1X2[real], 1 if elegido == real else 0])
    return salida.getvalue()

