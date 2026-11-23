"""services/agente_ciclo.py — el ciclo autónomo del agente: delega en el bot y el modelo, analiza con la IA por API, verifica contra el resultado, sigue equipos y guarda la memoria.

Cada 30 minutos (trabajo `ciclo_agente`, con la puerta del modo automático) el agente reparte cinco etapas como tareas persistentes del orquestador (`task_orchestrator.ciclo_agente`), vigila el resultado de cada una y deja constancia:
  1. descubrir     lee los partidos que el bot ya conoce para hoy, mañana y pasado (sin gastar cuota) y avisa si falta mañana.
  2. pronosticar   delega en el bot y el modelo (`laboratorio_pronosticos.registrar_proximos`): pronostica y guarda lo que falta; idempotente.
  3. analizar_ia   pide a la IA, por API, una hipótesis de los próximos partidos que el modelo ya cubre y que aún no tienen la suya (tope por ciclo y por día), y la guarda en sombra para compararla luego con el resultado.
  4. verificar     busca el resultado de lo que ya terminó y califica todo lo enlazado (bot, modelo e IA contra el resultado real).
  5. seguir        reconstruye el estado por equipo del modelo cada pocas horas (no en cada ciclo: es lo más pesado).
Todas las etapas son idempotentes: si el planificador clásico ya las corrió, no duplican. Los pronósticos de la IA nunca entran al consenso (`product-philosophy.md`: la IA explica y contrasta, no produce las probabilidades).
El resultado de cada ciclo se guarda en `ops_estado` (clave `ciclo`, lo lee el coordinador) y se resume en la memoria del agente (`AgentMemory`, un registro por día).
"""
from __future__ import annotations

import json
import logging
from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from backend.api.core.config import settings
from backend.api.core.horario import a_texto_utc, a_utc
from backend.api.core.tiempo import utc_ahora
from backend.api.models.agent_runtime import AgentMemory
from backend.api.models.partidos import PartidoDia
from backend.api.models.predicciones import PronosticoExperimental
from backend.api.services import ops_senales

log = logging.getLogger("laplace.agente_ciclo")
USUARIO = "sistema:agente"
ETAPAS = ("descubrir", "pronosticar", "analizar_ia", "verificar", "seguir")
TZ_CHILE = ZoneInfo("America/Santiago")
CLAVE_CICLO, CLAVE_SEGUIR = "ciclo", "ciclo_seguir"


def _ahora(ahora: datetime | None) -> datetime:
    return ahora or utc_ahora().replace(tzinfo=None)


# ───────────────────────────────────────────────────────────── etapas
async def etapa_descubrir(db: Session, ahora: datetime | None = None) -> dict:
    """Los partidos programados que el bot ya conoce (hoy, mañana y pasado). Solo lectura: no gasta cuota."""
    hoy = _ahora(ahora).replace(tzinfo=timezone.utc).astimezone(TZ_CHILE).date()
    fechas = [(hoy + timedelta(days=d)).isoformat() for d in (0, 1, 2)]
    filas = db.query(PartidoDia).filter(PartidoDia.fecha.in_(fechas), PartidoDia.status == "scheduled").all()
    por_dia = Counter(p.fecha for p in filas)
    return {"partidos": len(filas), "ligas": len({p.liga_nombre for p in filas if p.liga_nombre}), "hoy": por_dia.get(fechas[0], 0), "manana": por_dia.get(fechas[1], 0), "sin_partidos_manana": por_dia.get(fechas[1], 0) == 0}


async def etapa_pronosticar(db: Session) -> dict:
    """Delega en el bot y el modelo: pronostica y guarda los próximos partidos que faltan (idempotente, sin cuota)."""
    from backend.api.services import laboratorio_pronosticos

    resumen = laboratorio_pronosticos.registrar_proximos(db)
    db.commit()
    return dict(resumen)


async def etapa_analizar_ia(db: Session, *, generar=None, ahora: datetime | None = None) -> dict:
    """Hipótesis de la IA por API para los próximos partidos cubiertos por el modelo que aún no tienen la suya. Con tope por ciclo y por día."""
    if not (settings.LAB_IA_SIMPLE_ACTIVA and settings.AGENT_IA_ACTIVA):
        return {"omitida": True, "motivo": "la IA está apagada", "generadas": 0, "errores": 0}
    from backend.api.services import ia_simple_laboratorio, laboratorio_pronosticos
    from backend.api.services.ai_client import AnalisisIAError

    generar = generar or ia_simple_laboratorio.generar_hipotesis
    hoy = _ahora(ahora).strftime("%Y-%m-%d")
    hechas_hoy = db.query(PronosticoExperimental).filter(PronosticoExperimental.variante == "ia_simple", PronosticoExperimental.creado_en.like(f"{hoy}%")).count()
    cupo = max(0, min(settings.AGENTE_CICLO_IA_POR_CICLO, settings.AGENTE_CICLO_IA_POR_DIA - hechas_hoy))
    if cupo == 0:
        return {"generadas": 0, "errores": 0, "cupo_agotado": True, "hechas_hoy": hechas_hoy}
    con_ia = {pid for (pid,) in db.query(PronosticoExperimental.partido_id).filter(PronosticoExperimental.variante == "ia_simple").all()}
    cubiertos = (db.query(PronosticoExperimental).filter(PronosticoExperimental.variante == "laplace_modelo", PronosticoExperimental.resultado_real.is_(None))
                 .order_by(PronosticoExperimental.fecha_partido, PronosticoExperimental.hora_kickoff).limit(80).all())
    elegidos = [c for c in cubiertos if c.partido_id not in con_ia][:cupo]
    generadas = errores = 0
    for c in elegidos:
        try:
            hipotesis, crudo, proveedor, modelo = await generar(c.local, c.visitante, c.liga or "")
            laboratorio_pronosticos.registrar_ia_simple(db, partido_id=c.partido_id, fecha_partido=c.fecha_partido, local=c.local, visitante=c.visitante, liga=c.liga or "", hora_kickoff=c.hora_kickoff,
                                                        proveedor=proveedor, modelo=modelo, prompt_version=ia_simple_laboratorio.PROMPT_VERSION, respuesta=hipotesis, respuesta_cruda=crudo)
            db.commit()
            generadas += 1
        except (AnalisisIAError, ValueError):
            db.rollback()
            errores += 1
            log.warning("ciclo: la IA no produjo una hipótesis válida para %s", c.partido_id, exc_info=True)
    return {"generadas": generadas, "errores": errores, "candidatos": len(elegidos), "hechas_hoy": hechas_hoy + generadas}


async def etapa_verificar(db: Session) -> dict:
    """Busca el resultado de lo que ya terminó y califica todo lo enlazado (bot, modelo e IA contra el resultado real)."""
    from backend.api.services import verificacion

    verificacion.sembrar_pendientes(db)
    db.commit()
    async with httpx.AsyncClient() as client:
        r = await verificacion.procesar_vencidas(db, client)
    return {k: r.get(k) for k in ("revisadas", "final", "atrasadas")}


async def etapa_seguir(db: Session, ahora: datetime | None = None) -> dict:
    """Reconstruye el estado por equipo del modelo si pasaron las horas configuradas desde la última vez (es lo más pesado del ciclo)."""
    if not settings.ESTADO_VIVO_AUTOMATICO:
        return {"omitida": True, "motivo": "el estado vivo automático está apagado"}
    ahora = _ahora(ahora)
    previo, _ = ops_senales.leer_estado(db, CLAVE_SEGUIR)
    ultima = a_utc((previo or {}).get("en"))
    if ultima is not None and (ahora - ultima.replace(tzinfo=None)) < timedelta(hours=settings.AGENTE_CICLO_SEGUIR_HORAS):
        return {"omitida": True, "motivo": "se reconstruyó hace poco", "ultima": (previo or {}).get("en")}
    from backend.api.ml.laplace import estado_vivo

    r = estado_vivo.reconstruir(db)
    ops_senales.guardar_estado(db, CLAVE_SEGUIR, {"en": a_texto_utc(ahora)}, ahora)
    db.commit()
    return {"reconstruido": True, "detalle": str(r)[:160]}


async def ejecutar_etapa(db: Session, etapa: str) -> dict:
    if etapa == "descubrir":
        return await etapa_descubrir(db)
    if etapa == "pronosticar":
        return await etapa_pronosticar(db)
    if etapa == "analizar_ia":
        return await etapa_analizar_ia(db)
    if etapa == "verificar":
        return await etapa_verificar(db)
    if etapa == "seguir":
        return await etapa_seguir(db)
    raise ValueError(f"etapa del ciclo desconocida: {etapa}")


# ───────────────────────────────────────────────────────────── vigilancia y memoria
def evaluar_ciclo(res: dict) -> dict:
    """El agente mira lo que salió de cada etapa y dice si el ciclo estuvo bien. Función pura."""
    problemas: list[str] = []
    for etapa, r in res.items():
        if r.get("error"):
            problemas.append(f"{etapa}: falló ({str(r['error'])[:100]})")
    d = res.get("descubrir") or {}
    if d.get("sin_partidos_manana") and not d.get("error"):
        problemas.append("no hay partidos conocidos para mañana: hay que descubrirlos (colectar resultados gasta cuota y pide permiso)")
    v = res.get("verificar") or {}
    if (v.get("atrasadas") or 0) >= settings.OPS_ATRASADAS_AVISO:
        problemas.append(f"{v['atrasadas']} verificaciones atrasadas")
    i = res.get("analizar_ia") or {}
    if i.get("errores") and not i.get("generadas"):
        problemas.append("la IA no respondió en este ciclo")
    estado = "fallo" if any((r or {}).get("error") for r in res.values()) else "parcial" if problemas else "ok"
    return {"estado": estado, "problemas": problemas}


def texto_resumen(res: dict, evaluacion: dict, ahora_chile: str) -> str:
    d, p, i, v = (res.get(k) or {} for k in ("descubrir", "pronosticar", "analizar_ia", "verificar"))
    partes = [f"Ciclo de las {ahora_chile}: {d.get('partidos', 0)} partidos conocidos en {d.get('ligas', 0)} ligas",
              f"{p.get('registrados', 0)} pronósticos nuevos del modelo", f"{i.get('generadas', 0)} hipótesis de IA", f"{v.get('final', 0)} resultados verificados"]
    if evaluacion["problemas"]:
        partes.append("atención: " + "; ".join(evaluacion["problemas"]))
    return "; ".join(partes) + f" — estado {evaluacion['estado']}."


def guardar_memoria(db: Session, res: dict, evaluacion: dict, ahora: datetime | None = None) -> None:
    """Un registro de memoria por día (`ciclo:AAAA-MM-DD`): el último resumen y los totales del día."""
    ahora = _ahora(ahora)
    chile = ahora.replace(tzinfo=timezone.utc).astimezone(TZ_CHILE)
    clave = f"ciclo:{chile.date().isoformat()}"
    contenido = texto_resumen(res, evaluacion, chile.strftime("%H:%M"))
    fila = db.query(AgentMemory).filter(AgentMemory.agent_id == "laplace", AgentMemory.scope == "sistema", AgentMemory.topic_key == clave).first()
    previo = json.loads(fila.metadata_json or "{}") if fila else {}
    acum = {"ciclos": previo.get("ciclos", 0) + 1,
            "pronosticos_nuevos": previo.get("pronosticos_nuevos", 0) + int((res.get("pronosticar") or {}).get("registrados", 0)),
            "hipotesis_ia": previo.get("hipotesis_ia", 0) + int((res.get("analizar_ia") or {}).get("generadas", 0)),
            "verificados": previo.get("verificados", 0) + int((res.get("verificar") or {}).get("final", 0) or 0),
            "ciclos_con_problemas": previo.get("ciclos_con_problemas", 0) + (1 if evaluacion["estado"] != "ok" else 0)}
    marca = a_texto_utc(ahora)
    if fila is None:
        db.add(AgentMemory(agent_id="laplace", scope="sistema", owner_id=None, kind="ciclo", topic_key=clave, content=contenido, confidence=1.0, source="agente_ciclo",
                           metadata_json=json.dumps(acum, ensure_ascii=False), activo=1, sensibilidad="normal", creado_en=marca, actualizado_en=marca))
    else:
        fila.content, fila.metadata_json, fila.actualizado_en = contenido, json.dumps(acum, ensure_ascii=False), marca
    db.commit()


def cerrar_ciclo(db: Session, res: dict, ahora: datetime | None = None) -> dict:
    """Evalúa el ciclo, lo deja en el estado que lee el coordinador y en la memoria del agente."""
    ahora = _ahora(ahora)
    evaluacion = evaluar_ciclo(res)
    resumen = {"en": a_texto_utc(ahora), **evaluacion, "etapas": res}
    ops_senales.guardar_estado(db, CLAVE_CICLO, resumen, ahora)
    db.commit()
    try:
        guardar_memoria(db, res, evaluacion, ahora)
    except Exception:  # noqa: BLE001 — la memoria es accesoria: el ciclo no falla por ella
        db.rollback()
        log.warning("ciclo: no se pudo guardar la memoria del día", exc_info=True)
    return resumen
