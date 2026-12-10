"""ops_senales.py — lo que el backend sabe de su propia salud, en un solo lugar, para que el coordinador (otro proceso) lo vigile (OP-1 y OP-2).

- **Cuotas restantes:** se leen de las cabeceras de las respuestas que el bot YA hace (`get_con_reintento_429`, `cuerpo_api_football`): ninguna petición nueva contra una API con cuota.
  Un 429 marca la fuente como agotada. La instantánea vive en memoria y se persiste junto al latido (`ops_estado`).
- **Latido:** una marca por minuto; si el coordinador ve que falta, el backend está caído o congelado (nada dentro del backend puede decirlo).
- **Señales pesadas del modelo** (deriva y cadena de sellos): se calculan cada hora (`revisar_modelo`) y se leen guardadas.
`recoger_senales` junta todo en un diccionario plano que sirve `GET /api/v1/ops/senales`.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import threading
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from backend.api.core.config import settings
from backend.api.core.horario import a_texto_utc, a_utc
from backend.api.core.tiempo import utc_ahora
from backend.api.models.metricas import EstadoFuenteDeportiva
from backend.api.models.ops import OpsEstado

log = logging.getLogger("laplace.ops_senales")

_CUOTAS: dict[str, dict] = {}
_LOCK = threading.Lock()
_CABECERAS_RESTANTE = ("x-ratelimit-requests-remaining", "x-requests-remaining", "x-ratelimit-remaining-day", "x-requests-available-day")
_CABECERAS_LIMITE = ("x-ratelimit-requests-limit", "x-ratelimit-limit-day", "x-requests-limit")


def nombre_de_fuente(fuente: str) -> str:
    f = (fuente or "").lower()
    for clave, nombre in (("livescore", "livescore6"), ("odds", "the-odds-api"), ("bsd", "bsd"), ("api-football", "api-football"), ("apifootball", "api-football"), ("football-data", "football-data")):
        if clave in f:
            return nombre
    return f or "desconocida"


def _numero(valor: object) -> int | None:
    try:
        return int(float(str(valor).strip()))
    except (TypeError, ValueError):
        return None


def _campo_ratelimit(valor: object, clave: str) -> int | None:
    """Un campo numérico (`r`, `q`…) de las cabeceras estándar `RateLimit` / `RateLimit-Policy`."""
    m = re.search(rf";\s*{clave}=(\d+)", str(valor or ""))
    return int(m.group(1)) if m else None


def anotar_cuota(fuente: str, restante: int | None, limite: int | None = None, *, agotada: bool = False, ahora: datetime | None = None) -> None:
    """Guarda en memoria lo último que se sabe de la cuota de una fuente (`restante`/`limite` en peticiones; `agotada` si respondió 429)."""
    nombre = nombre_de_fuente(fuente)
    ahora = ahora or utc_ahora().replace(tzinfo=None)
    with _LOCK:
        previo = _CUOTAS.get(nombre, {})
        limite = limite if limite else previo.get("limite")
        if restante is None and not agotada:
            return
        valor = 0 if agotada else restante
        _CUOTAS[nombre] = {"restante": valor, "limite": limite, "agotada": bool(agotada or valor == 0), "visto_en": a_texto_utc(ahora)}


def anotar_cuota_de_respuesta(fuente: str, respuesta: object) -> None:
    """Lee las cabeceras de cuota de una respuesta HTTP (tolerante: nunca lanza, una cabecera rara no puede romper una consulta)."""
    try:
        cab = {str(k).lower(): v for k, v in dict(getattr(respuesta, "headers", {}) or {}).items()}
        if getattr(respuesta, "status_code", 200) == 429:
            anotar_cuota(fuente, 0, _numero(next((cab[c] for c in _CABECERAS_LIMITE if c in cab), None)), agotada=True)
            return
        restante = _numero(next((cab[c] for c in _CABECERAS_RESTANTE if c in cab), None))
        limite = _numero(next((cab[c] for c in _CABECERAS_LIMITE if c in cab), None))
        if restante is None:
            restante = _campo_ratelimit(cab.get("ratelimit"), "r")   # BSD: `RateLimit: "football";r=7213;t=52800`
        if limite is None:
            limite = _campo_ratelimit(cab.get("ratelimit-policy"), "q")   # BSD: `RateLimit-Policy: "football";q=7500;w=86400`
        if limite is None and restante is not None and "x-requests-used" in cab and _numero(cab["x-requests-used"]) is not None:
            limite = restante + _numero(cab["x-requests-used"])   # The Odds API: usadas + restantes
        anotar_cuota(fuente, restante, limite)
    except Exception:  # noqa: BLE001
        log.debug("no se pudo leer la cuota de %s", fuente, exc_info=True)


def instantanea_cuotas() -> dict[str, dict]:
    with _LOCK:
        copia = {k: dict(v) for k, v in _CUOTAS.items()}
    for v in copia.values():
        v["pct_restante"] = round(v["restante"] / v["limite"], 4) if v.get("limite") and v.get("restante") is not None else None
    return copia


def reiniciar_cuotas() -> None:
    """Solo para pruebas."""
    with _LOCK:
        _CUOTAS.clear()


# ───────────────────────────────────────────────────────────── estado compartido en la base
def guardar_estado(db: Session, clave: str, valor: dict, ahora: datetime | None = None) -> None:
    ahora_txt = a_texto_utc(ahora or utc_ahora().replace(tzinfo=None))
    fila = db.get(OpsEstado, clave)
    if fila is None:
        db.add(OpsEstado(clave=clave, valor_json=json.dumps(valor, ensure_ascii=False), actualizado_en=ahora_txt))
    else:
        fila.valor_json, fila.actualizado_en = json.dumps(valor, ensure_ascii=False), ahora_txt
    db.commit()


def leer_estado(db: Session, clave: str) -> tuple[dict | None, str | None]:
    fila = db.get(OpsEstado, clave)
    if fila is None:
        return None, None
    try:
        return json.loads(fila.valor_json), fila.actualizado_en
    except ValueError:
        return None, fila.actualizado_en


def latido(db: Session, ahora: datetime | None = None) -> None:
    """Marca que el backend está vivo y persiste las cuotas conocidas. Va cada minuto desde el planificador."""
    ahora = ahora or utc_ahora().replace(tzinfo=None)
    guardar_estado(db, "latido", {"en": a_texto_utc(ahora)}, ahora)
    cuotas = instantanea_cuotas()
    if cuotas:
        previo, _ = leer_estado(db, "cuotas")
        guardar_estado(db, "cuotas", {**(previo or {}), **cuotas}, ahora)


def revisar_modelo(db: Session, ahora: datetime | None = None) -> dict:
    """Deriva del modelo activo y verificación de la cadena de sellos; es pesado, por eso va cada hora y se lee guardado."""
    from backend.api.ml.laplace import auditoria, deriva, registro

    resultado: dict = {"deriva": None, "cadena": None}
    try:
        activo = registro.modelo_vigente(db)
        if activo is not None:
            d = deriva.deriva_de_salidas(db, activo.id)
            resultado["deriva"] = {"alarma": bool(d.get("alarma")), "psi": d.get("psi"), "motivo": d.get("motivo")}
    except Exception as exc:  # noqa: BLE001
        log.warning("revisar_modelo: error ignorado a propósito (el flujo sigue)", exc_info=True)
        resultado["deriva"] = {"error": type(exc).__name__}
    try:
        c = auditoria.verificar_cadena(db)
        resultado["cadena"] = {"ok": bool(c.get("ok")), "detalle": str(c.get("motivo") or c.get("primera_ruptura") or "")[:200]}
    except Exception as exc:  # noqa: BLE001
        log.warning("revisar_modelo: error ignorado a propósito (el flujo sigue)", exc_info=True)
        resultado["cadena"] = {"error": type(exc).__name__}
    try:
        resultado["rps_vivo"] = _rps_vivo(db)
    except Exception as exc:  # noqa: BLE001 — una señal accesoria no rompe la revisión
        log.warning("revisar_modelo: error ignorado a propósito (el flujo sigue)", exc_info=True)
        resultado["rps_vivo"] = {"error": type(exc).__name__}
    guardar_estado(db, "modelo", resultado, ahora)
    return resultado


def comparar_rps(n_vivo: int, rps_vivo: float | None, rps_historico: float | None, umbral: float | None = None, n_min: int | None = None) -> dict:
    """MD-13: el RPS en vivo contra el histórico del mismo modelo. Solo alarma con muestra suficiente y empeoramiento (mayor RPS = peor) por encima del umbral.

    El umbral por defecto es 0,03 con n ≥ 100: con una desviación del RPS por partido cercana a 0,14 (INFERIDO, no medido), el error estándar de la media a n = 100 es ≈ 0,014 y 0,03 son ≈ 2 errores estándar.
    """
    umbral = settings.OPS_RPS_VIVO_UMBRAL if umbral is None else umbral
    n_min = settings.OPS_RPS_VIVO_N_MIN if n_min is None else n_min
    base = {"n": n_vivo, "rps_vivo": rps_vivo, "rps_historico": rps_historico, "umbral": umbral, "n_min": n_min}
    if rps_vivo is None or rps_historico is None or n_vivo < n_min:
        return {**base, "alarma": False, "diferencia": None, "motivo": "muestra insuficiente"}
    dif = round(rps_vivo - rps_historico, 5)
    return {**base, "alarma": dif > umbral, "diferencia": dif, "motivo": "peor que el histórico" if dif > umbral else "dentro de lo esperado"}


def _rps_vivo(db: Session) -> dict:
    """Lee la última evaluación en vivo y la histórica del modelo vigente (ya guardadas; no calcula nada pesado)."""
    from sqlalchemy import select

    from backend.api.ml.laplace import registro
    from backend.api.models.ml_modelo import MlEvaluacion

    activo = registro.modelo_vigente(db)
    if activo is None:
        return comparar_rps(0, None, None)

    def ultima(origen: str):
        return db.scalars(select(MlEvaluacion).where(MlEvaluacion.modelo_id == activo.id, MlEvaluacion.origen == origen).order_by(MlEvaluacion.id.desc())).first()

    vivo, hist = ultima("vivo"), ultima("historica")
    return comparar_rps(vivo.n if vivo else 0, vivo.rps if vivo else None, hist.rps if hist else None)


# ───────────────────────────────────────────────────────────── todas las señales
def _trabajos(db: Session, ahora: datetime) -> list[dict]:
    from backend.api.db import scheduler_repo
    from backend.api.routers.scheduler import VENTANA_MINUTOS, _estado_run

    salida = []
    for nombre, ventana in VENTANA_MINUTOS.items():
        ok = scheduler_repo.ultimo_run_exitoso(db, nombre)
        estado = _estado_run(ok.ejecutado_en if ok else None, ventana, ahora.replace(tzinfo=None) if ahora.tzinfo is None else ahora)
        salida.append({"nombre": nombre, "estado": estado["estado"], "atrasado": estado["atrasado"], "edad_minutos": estado["edad_minutos"], "ultimo_exitoso_en": ok.ejecutado_en if ok else None})
    return salida


def _automatico(db: Session) -> dict:
    """El interruptor maestro (modo_automatico); ante un fallo de lectura, activo."""
    try:
        from backend.api.services import modo_automatico

        e = modo_automatico.leer(db)
        return {"activo": bool(e["activo"]), "cambiado_en": e["cambiado_en"], "cambiado_por": e["cambiado_por"], "motivo": e["motivo"]}
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).warning("no se pudo leer el modo automático", exc_info=True)
        return {"activo": True}


def _ciclo(db: Session, ahora: datetime) -> dict | None:
    """El último ciclo del agente (agente_ciclo): cuándo fue, cómo salió y qué problemas vio; None si nunca corrió."""
    valor, _ = leer_estado(db, "ciclo")
    if not valor:
        return None
    en = a_utc(valor.get("en"))
    return {"en": valor.get("en"), "edad_min": int((ahora - en.replace(tzinfo=None)).total_seconds() // 60) if en else None, "estado": valor.get("estado"), "problemas": valor.get("problemas", []), "etapas": _etapas_recortadas(valor.get("etapas"))}


def _etapas_recortadas(etapas: object) -> dict[str, dict]:
    """Lo que cada etapa del ciclo produjo, solo con valores simples (números, booleanos y textos cortos): es lo que ve el panel del administrador."""
    if not isinstance(etapas, dict):
        return {}
    salida: dict[str, dict] = {}
    for nombre, r in etapas.items():
        if not isinstance(r, dict):
            continue
        salida[str(nombre)] = {str(k): (v[:160] if isinstance(v, str) else v) for k, v in r.items() if isinstance(v, (int, float, bool, str)) or v is None}
    return salida


def _breakers() -> dict[str, str]:
    from backend.api.services import circuit_breaker

    return {nombre: str(b.estado.value if hasattr(b.estado, "value") else b.estado) for nombre, b in circuit_breaker._registro.items()}  # noqa: SLF001


def _ia_fuera() -> dict[str, int]:
    from backend.api.services import ai_client

    return ai_client.proveedores_fuera()


def _recursos() -> dict:
    from backend.api.core.config import settings

    raiz = Path(__file__).resolve().parents[3]
    libre = round(shutil.disk_usage(raiz).free / 1e9, 1)
    base = 0.0
    if settings.DATABASE_URL.startswith("sqlite:///"):
        ruta = Path(settings.DATABASE_URL.removeprefix("sqlite:///"))
        ruta = ruta if ruta.is_absolute() else raiz / ruta
        base = round(ruta.stat().st_size / 1e6, 1) if ruta.exists() else 0.0
    return {"disco_libre_gb": libre, "base_mb": base}


def recoger_senales(db: Session, scheduler_corriendo: bool | None = None, ahora: datetime | None = None) -> dict:
    """Todas las señales del backend en un diccionario plano (solo lectura; ninguna consulta gasta cuota de una API)."""
    from backend.api.core.esquema import estado_esquema
    from backend.api.services import verificacion

    ahora = ahora or utc_ahora().replace(tzinfo=None)
    marca, _ = leer_estado(db, "latido")
    en = a_utc((marca or {}).get("en"))
    guardadas, _ = leer_estado(db, "cuotas")
    cuotas = {**(guardadas or {}), **instantanea_cuotas()}
    modelo, revisado = leer_estado(db, "modelo")
    fuentes = [{"fuente": f.fuente, "configurada": bool(f.configurada), "saludable": bool(f.saludable), "detalle": f.detalle, "verificado_en": f.verificado_en,
                "cuota_restante": f.cuota_restante} for f in db.query(EstadoFuenteDeportiva).all()]
    return {
        "generado_en": a_texto_utc(ahora),
        "latido": {"en": (marca or {}).get("en"), "edad_s": int((ahora - en).total_seconds()) if en else None},
        "esquema": estado_esquema(),
        "scheduler": {"corriendo": scheduler_corriendo, "trabajos": _trabajos(db, ahora)},
        "verificacion": verificacion.estado_cola(db, ahora),
        "cuotas": cuotas,
        "fuentes": fuentes,
        "breakers": _breakers(),
        "ia": {"fuera": _ia_fuera()},
        "modelo": {**(modelo or {"deriva": None, "cadena": None}), "revisado_en": revisado},
        "recursos": _recursos(),
        "automatico": _automatico(db),
        "ciclo": _ciclo(db, ahora),
    }
