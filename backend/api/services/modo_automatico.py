"""services/modo_automatico.py — el interruptor maestro del sistema automático de Laplace.

Con el modo **activo** (por defecto) todo corre solo: descubre ligas y partidos, pronostica y guarda, verifica el resultado y lo compara, sigue equipos y ligas y aprende (planificador del backend + coordinador del agente).
Con el modo **en pausa** se detienen los trabajos programados que producen o gastan algo; **siguen** el latido, la revisión del modelo, la limpieza de trabajos colgados y la purga, para que la vigilancia no se apague
y el coordinador avise de que el sistema está en pausa (no de «trabajos atrasados»). Pausar no borra nada.

El estado vive en `ops_estado` (clave `automatico`), igual que el latido, y lo cambia un administrador desde la web, la PWA o `POST /api/v1/ops/automatico`. Si no se puede leer el estado, **el sistema sigue activo**
(nunca se detiene en silencio por un fallo de lectura).
"""
from __future__ import annotations

import functools
import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from backend.api.core.horario import a_texto_utc
from backend.api.core.tiempo import utc_ahora
from backend.api.services import ops_senales

log = logging.getLogger("laplace.modo_automatico")

CLAVE = "automatico"
# Trabajos que NO se detienen con la pausa: son la vigilancia y la limpieza.
EXENTOS = frozenset({"ops_latido", "ops_revision_modelo", "ops_revision_modelo_arranque", "mantenimiento_jobs_colgados", "purga_datos_viejos"})
# El recorrido completo, en el orden en que ocurre; cada etapa nombra los trabajos (lógicos, de `scheduler_runs`) que la sostienen.
ETAPAS = (
    ("descubrir", "Ver ligas y partidos", ("colector_resultados", "wfd_top_picks", "fuentes_deportivas_health")),
    ("pronosticar", "Pronosticar y guardar", ("modelo_laplace_sombra", "refresco_cuotas", "laplace_agents_autoeval")),
    ("verificar", "Verificar y comparar con el resultado", ("verificar_partidos", "wfe_resultados")),
    ("orquestar", "El agente orquesta: bot, IA y referencias, y vigila", ("ciclo_agente",)),
    ("aprender", "Aprender y reportar", ("modelo_laplace_reentreno", "reajuste_modelos", "informe_semanal", "informe_diario")),
)
POR_DEFECTO = {"activo": True, "cambiado_en": None, "cambiado_por": None, "motivo": None}


def leer(db: Session) -> dict:
    """El estado guardado; sin registro, el sistema está activo."""
    valor, _ = ops_senales.leer_estado(db, CLAVE)
    return {**POR_DEFECTO, **(valor or {})}


def esta_activo(db: Session | None = None) -> bool:
    """True si el sistema debe trabajar. Ante cualquier fallo de lectura, True."""
    try:
        if db is not None:
            return bool(leer(db)["activo"])
        from backend.api.db.session import SessionLocal

        with SessionLocal() as sesion:
            return bool(leer(sesion)["activo"])
    except Exception:  # noqa: BLE001 — un fallo de lectura nunca detiene el sistema
        log.warning("no se pudo leer el modo automático; se asume activo", exc_info=True)
        return True


def fijar(db: Session, activo: bool, quien: str, motivo: str | None = None, ahora: datetime | None = None) -> dict:
    """Activa o pausa el sistema; queda quién, cuándo y por qué."""
    ahora = ahora or utc_ahora().replace(tzinfo=None)
    nuevo = {"activo": bool(activo), "cambiado_en": a_texto_utc(ahora), "cambiado_por": str(quien)[:80], "motivo": (motivo or "")[:200] or None}
    ops_senales.guardar_estado(db, CLAVE, nuevo, ahora)
    log.warning("modo automático %s por %s", "ACTIVADO" if activo else "EN PAUSA", quien)
    return nuevo


def con_compuerta(nombre: str, funcion):
    """Envuelve un trabajo para que no haga nada mientras el modo está en pausa."""

    @functools.wraps(funcion)
    async def envuelta(*args, **kwargs):
        if not esta_activo():
            log.info("modo automático en pausa: se omite %s", nombre)
            return None
        return await funcion(*args, **kwargs)

    return envuelta


def instalar_compuerta(planificador) -> int:
    """Pone la puerta a todos los trabajos del planificador salvo los exentos. Devuelve cuántos protegió."""
    protegidos = 0
    for trabajo in planificador.get_jobs():
        if trabajo.id in EXENTOS:
            continue
        trabajo.modify(func=con_compuerta(trabajo.id, trabajo.func))
        protegidos += 1
    return protegidos


def estado_completo(db: Session, ahora: datetime | None = None) -> dict:
    """Interruptor, recorrido por etapas (con el último éxito de cada trabajo) y lo que el sistema lleva guardado hoy."""
    from backend.api.models.predicciones import PronosticoExperimental
    from backend.api.models.verificacion import Verificacion

    ahora = ahora or utc_ahora().replace(tzinfo=None)
    desde = a_texto_utc(ahora - timedelta(hours=24))
    trabajos = {t["nombre"]: t for t in ops_senales._trabajos(db, ahora)}  # noqa: SLF001
    etapas = []
    for codigo, titulo, nombres in ETAPAS:
        lista = [{"nombre": n, "estado": trabajos[n]["estado"], "atrasado": trabajos[n]["atrasado"], "edad_minutos": trabajos[n]["edad_minutos"]} for n in nombres if n in trabajos]
        etapas.append({"codigo": codigo, "titulo": titulo, "trabajos": lista, "atrasada": any(t["atrasado"] and t["estado"] != "nunca" for t in lista)})
    guardado = {
        "pronosticos_24h": db.query(PronosticoExperimental).filter(PronosticoExperimental.creado_en >= desde.replace("T", " ")[:19]).count()
        or db.query(PronosticoExperimental).filter(PronosticoExperimental.creado_en >= desde).count(),
        "verificados_24h": db.query(Verificacion).filter(Verificacion.estado == "final", Verificacion.resuelto_en >= desde).count(),
        "en_cola": db.query(Verificacion).filter(Verificacion.estado.in_(verificacion_abiertos())).count(),
    }
    ciclo, _ = ops_senales.leer_estado(db, "ciclo")
    return {**leer(db), "etapas": etapas, "guardado": guardado, "exentos": sorted(EXENTOS), "ciclo": ciclo}


def verificacion_abiertos() -> tuple[str, ...]:
    from backend.api.services import verificacion

    return tuple(verificacion.ESTADOS_ABIERTOS)
