"""services/cuotas_admin.py — leer y cambiar los topes de cuota que `core/cuotas.py` consulta (los usan `GET` y `POST /api/v1/ops/cuotas` y `laplace cuotas`).

Los ajustes viven en `ops_estado` (clave `cuotas`): valen en el siguiente trabajo, sin reiniciar. Cada ajuste guarda quién y cuándo lo cambió. «Sin límite» exige confirmación explícita de quien lo pide
(«mi plan es mensual y no cobra por consumo») y NO apaga los avisos de cuota baja ni el apartado de un proveedor que responde 429 o 402 (eso no depende de estos topes).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from backend.api.core import cuotas
from backend.api.core.horario import a_texto_utc, dia_de_cuota
from backend.api.core.tiempo import utc_ahora
from backend.api.services import ops_senales

PREGUNTA_SIN_LIMITE = "¿Tu plan con esta fuente es mensual y no cobra por consumo? «Sin límite» deja de frenar las peticiones; los avisos de cuota baja y el apartado por 429 o 402 siguen activos."


def leer(db: Session) -> dict:
    valor, _ = ops_senales.leer_estado(db, cuotas.CLAVE_ESTADO)
    return valor if isinstance(valor, dict) else {}


def _guardar(db: Session, ajustes: dict, ahora: datetime | None = None) -> None:
    ops_senales.guardar_estado(db, cuotas.CLAVE_ESTADO, ajustes, ahora)
    db.commit()
    cuotas.reiniciar_cache()


def fijar(db: Session, clave: str, modo: str, valor: object, quien: str, confirmar_sin_limite: bool = False, ahora: datetime | None = None) -> dict:
    """Guarda el ajuste de un tope. `ValueError` con el motivo si el modo o el valor no valen o si «sin límite» no se confirmó; `KeyError` si la clave no existe."""
    cuotas.tope(clave)
    if modo == "defecto":
        return restablecer(db, quien, clave, ahora)
    ajuste = cuotas.validar(clave, modo, valor)
    if ajuste["modo"] == "sin_limite" and not confirmar_sin_limite:
        raise ValueError("«sin límite» pide confirmación explícita")
    ahora = ahora or utc_ahora().replace(tzinfo=None)
    ajustes = leer(db)
    ajustes[clave] = {**ajuste, "cambiado_en": a_texto_utc(ahora), "cambiado_por": quien}
    _guardar(db, ajustes, ahora)
    return ajustes[clave]


def restablecer(db: Session, quien: str, clave: str | None = None, ahora: datetime | None = None) -> dict:
    """Quita el ajuste de una fuente (o de todas): vuelve a valer el entorno o el defecto del código."""
    if clave is not None:
        cuotas.tope(clave)
    ajustes = leer(db)
    quitados = [k for k in ajustes if clave is None or k == clave]
    for k in quitados:
        ajustes.pop(k, None)
    _guardar(db, ajustes, ahora)
    return {"restablecidos": quitados, "cambiado_por": quien}


def consumo_hoy(db: Session, ahora: datetime | None = None) -> dict[str, dict]:
    """Lo gastado hoy y, si la fuente lo informó, lo que le queda, por tope. Solo lectura: no hace ninguna petición."""
    from backend.api.db.cache import leer_stats_cache
    from backend.api.models.predicciones import AnalisisComparativo, PronosticoExperimental

    ahora = ahora or utc_ahora().replace(tzinfo=None)
    dia_utc = ahora.strftime("%Y-%m-%d")   # `creado_en` de las filas se guarda en UTC
    dia = dia_de_cuota(ahora)               # los topes de cuota cuentan por día de Chile (H10)
    odds = leer_stats_cache(db, f"consumo:the_odds_api:{dia}") or {}
    colector = leer_stats_cache(db, f"consumo:colector:{dia}") or {}
    apif = ops_senales.leer_estado(db, f"apif_ref:{dia}")[0] or {}
    ia_hoy = db.query(PronosticoExperimental.id).filter(PronosticoExperimental.variante == "ia_simple", PronosticoExperimental.creado_en.like(f"{dia_utc}%")).count()
    bot_hoy = db.query(AnalisisComparativo.id).filter(AnalisisComparativo.fecha == dia).count()
    return {
        "odds_refresco_dia": {"gastado": int(odds.get("peticiones", 0)), "restante_fuente": odds.get("restante_api")},
        "colector_peticiones_dia": {"gastado": int(colector.get("peticiones", 0)), "restante_fuente": colector.get("restante_api")},
        "apif_referencia_dia": {"gastado": int(apif.get("peticiones", 0)), "restante_fuente": None},
        "ia_hipotesis_dia": {"gastado": ia_hoy, "restante_fuente": None},
        "bot_partidos_dia": {"gastado": bot_hoy, "restante_fuente": None},
    }


def estado_completo(db: Session, ahora: datetime | None = None) -> dict:
    """Cada tope con su valor vigente, de dónde sale, quién lo cambió y lo gastado hoy; más la pregunta que se hace antes de «sin límite»."""
    ajustes = leer(db)
    consumo = consumo_hoy(db, ahora)
    filas = []
    for c in cuotas.catalogo():
        a = ajustes.get(c["clave"]) if isinstance(ajustes.get(c["clave"]), dict) else {}
        filas.append({**c, "cambiado_por": a.get("cambiado_por"), "cambiado_en": a.get("cambiado_en"), "hoy": consumo.get(c["clave"])})
    return {"topes": filas, "confirmacion_sin_limite": PREGUNTA_SIN_LIMITE, "ejemplos": [20, 30, 50]}
