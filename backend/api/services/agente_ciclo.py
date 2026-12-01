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
ETAPAS = ("descubrir", "pronosticar", "bot", "analizar_ia", "verificar", "seguir")
CLAVE_BOT = "bot_etapa"
BOT_CADA_MIN = 120   # el análisis completo del bot corre cada 2 horas como máximo; los topes diarios los fija `core/cuotas.py`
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


REFERENCIAS_POR_CICLO = 5


async def etapa_referencia_api(db: Session, *, ahora: datetime | None = None, pedir=None) -> dict:
    """AUT-12: la predicción de API-Football de cada partido próximo, guardada como `api_football_prediction` (referencia, sin peso en el consenso).

    Solo para partidos con id de API-Football ya conocido (lo resuelve el análisis del bot): buscarlo costaría peticiones de más. Respeta el tope diario ajustable (`apif_referencia_dia`, que cuenta
    las peticiones hechas hoy aunque vengan vacías) y un máximo por ciclo; los mejor evaluados primero. Sin clave de la fuente, se omite y lo dice."""
    from backend.api.core import cuotas
    from backend.api.services import laboratorio_pronosticos, prioridad_evidencia
    from backend.api.services.laboratorio_modelo_laplace import HORIZONTE, MARGEN_ANTES_DEL_PARTIDO, _inicio_estimado

    if not (settings.SPORTS_API_KEY or "").strip():
        return {"omitida": True, "motivo": "no hay clave de API-Football"}
    ahora = _ahora(ahora)
    ahora_utc = ahora.replace(tzinfo=timezone.utc) if ahora.tzinfo is None else ahora.astimezone(timezone.utc)
    clave_dia = f"apif_ref:{ahora_utc.astimezone(TZ_CHILE).date().isoformat()}"
    gastadas = int((ops_senales.leer_estado(db, clave_dia)[0] or {}).get("peticiones", 0))
    cupo = max(0, min(REFERENCIAS_POR_CICLO, cuotas.valor("apif_referencia_dia") - gastadas))
    if cupo == 0:
        return {"registradas": 0, "peticiones": 0, "cupo_agotado": True, "gastadas_hoy": gastadas}
    con_referencia = {pid for (pid,) in db.query(PronosticoExperimental.partido_id).filter(PronosticoExperimental.variante == "api_football_prediction").all()}
    hoy = ahora_utc.astimezone(TZ_CHILE).date()
    fechas = {(hoy + timedelta(days=d)).isoformat() for d in (0, 1, 2)}
    candidatos = []
    for p in (db.query(PartidoDia).filter(PartidoDia.fecha.in_(fechas), PartidoDia.status == "scheduled", PartidoDia.apifootball_fixture_id.isnot(None)).order_by(PartidoDia.fecha, PartidoDia.hora_chile).all()):
        if not (p.local and p.visitante and p.match_id) or str(p.match_id) in con_referencia:
            continue
        inicio = _inicio_estimado(p)
        if inicio is None or inicio <= ahora_utc + MARGEN_ANTES_DEL_PARTIDO or inicio > ahora_utc + HORIZONTE:
            continue
        candidatos.append((p, inicio))
    ranking = prioridad_evidencia.ranking(db)
    candidatos.sort(key=lambda par: (par[0].fecha, *prioridad_evidencia.clave_de_orden(par[0].liga_nombre, ranking)))
    if pedir is None:
        import httpx as _httpx

        from backend.api.services import top_picks

        cliente = _httpx.AsyncClient()

        async def pedir(fixture_id):
            lista = (await top_picks._apif_get(cliente, f"predictions?fixture={fixture_id}")).get("response") or []   # noqa: SLF001
            return lista[0] if lista else None
    peticiones = registradas = 0
    for p, inicio in candidatos[:cupo]:
        peticiones += 1
        respuesta = await pedir(p.apifootball_fixture_id)
        if not respuesta:
            continue
        laboratorio_pronosticos.registrar_referencia_api_football(db, partido_id=str(p.match_id), fecha_partido=p.fecha, local=p.local, visitante=p.visitante, liga=p.liga_nombre or "",
                                                                  hora_kickoff=inicio.strftime("%Y-%m-%dT%H:%M:%S"), respuesta=respuesta)
        registradas += 1
    ops_senales.guardar_estado(db, clave_dia, {"peticiones": gastadas + peticiones}, ahora)
    db.commit()
    return {"registradas": registradas, "peticiones": peticiones, "gastadas_hoy": gastadas + peticiones}


def _candidatos_para_ia(db: Session, ahora: datetime) -> list:
    """Los partidos próximos para los que se pide la hipótesis de la IA: los que el modelo ya cubre y TODOS los partidos conocidos de hoy a pasado mañana que no empiezan en menos de 30 minutos ni
    pasado el horizonte del laboratorio. Primero la fecha más cercana y, dentro de ella, las ligas mejor evaluadas (`prioridad_evidencia`); dentro de una liga, por hora."""
    from types import SimpleNamespace

    from backend.api.services import prioridad_evidencia
    from backend.api.services.laboratorio_modelo_laplace import HORIZONTE, MARGEN_ANTES_DEL_PARTIDO, _inicio_estimado

    ahora_utc = ahora.replace(tzinfo=timezone.utc) if ahora.tzinfo is None else ahora.astimezone(timezone.utc)
    por_id: dict[str, object] = {}
    for f in (db.query(PronosticoExperimental).filter(PronosticoExperimental.variante == "laplace_modelo", PronosticoExperimental.resultado_real.is_(None))
              .order_by(PronosticoExperimental.fecha_partido, PronosticoExperimental.hora_kickoff).limit(200).all()):
        por_id[f.partido_id] = SimpleNamespace(partido_id=f.partido_id, fecha_partido=f.fecha_partido, local=f.local, visitante=f.visitante, liga=f.liga or "", hora_kickoff=f.hora_kickoff)
    hoy = ahora_utc.astimezone(TZ_CHILE).date()
    fechas = {(hoy + timedelta(days=d)).isoformat() for d in (0, 1, 2)}
    for p in (db.query(PartidoDia).filter(PartidoDia.fecha.in_(fechas), PartidoDia.status == "scheduled").order_by(PartidoDia.fecha, PartidoDia.hora_chile).limit(3000).all()):
        if not (p.local and p.visitante and p.match_id) or str(p.match_id) in por_id:
            continue
        inicio = _inicio_estimado(p)
        if inicio is None or inicio <= ahora_utc + MARGEN_ANTES_DEL_PARTIDO or inicio > ahora_utc + HORIZONTE:
            continue
        por_id[str(p.match_id)] = SimpleNamespace(partido_id=str(p.match_id), fecha_partido=p.fecha, local=p.local, visitante=p.visitante, liga=p.liga_nombre or "",
                                                  hora_kickoff=inicio.strftime("%Y-%m-%dT%H:%M:%S"))
    ranking = prioridad_evidencia.ranking(db)
    return sorted(por_id.values(), key=lambda c: (c.fecha_partido, *prioridad_evidencia.clave_de_orden(c.liga, ranking), c.hora_kickoff or ""))


def _ya_empezo(hora_kickoff: str | None, ahora: datetime) -> bool:
    """Verdadero si la hora de inicio (UTC) ya pasó. Sin hora no se asume nada: se deja pasar y que decida el laboratorio."""
    inicio = a_utc(hora_kickoff) if hora_kickoff else None
    return inicio is not None and inicio.replace(tzinfo=None) <= ahora.replace(tzinfo=None)


async def etapa_bot(db: Session, *, ahora: datetime | None = None, correr=None) -> dict:
    """El bot (consenso, comparadores del motor, `analisis_comparativo`) pronostica solo: corre el análisis completo de hoy y mañana con el mismo núcleo que ya usaba la auto-evaluación de las 08:00,
    pero dentro del ciclo del agente, con el tope diario ajustable (`bot_partidos_dia`) y los mejor evaluados primero. Idempotente (lo ya analizado se salta) y, para no repetir la lectura de fixtures y
    el cálculo, a lo más cada `BOT_CADA_MIN` minutos. No usa IA (`con_ia=False`): la IA simple tiene su propia etapa y nunca entra al consenso."""
    ahora = _ahora(ahora)
    previo, _ = ops_senales.leer_estado(db, CLAVE_BOT)
    ultimo = a_utc((previo or {}).get("en"))
    if ultimo is not None and ahora.replace(tzinfo=None) - ultimo.replace(tzinfo=None) < timedelta(minutes=BOT_CADA_MIN):
        return {"omitida": True, "motivo": f"ya corrió hace menos de {BOT_CADA_MIN} min"}
    if correr is None:
        import laplace_agents

        correr = laplace_agents.ejecutar_ciclo_autoevaluacion
    async with httpx.AsyncClient() as client:
        r = await correr(db, client)
    ops_senales.guardar_estado(db, CLAVE_BOT, {"en": a_texto_utc(ahora)}, ahora)
    db.commit()
    return {"analizados": int(r.get("analizados", 0)), "errores": int(r.get("errores", 0)), "candidatos": int(r.get("candidatos_liga_conocida", 0)), "ya_existian": int(r.get("ya_existian", 0))}


async def etapa_analizar_ia(db: Session, *, generar=None, ahora: datetime | None = None) -> dict:
    """Hipótesis de la IA por API para los próximos partidos cubiertos por el modelo que aún no tienen la suya. Con tope por ciclo y por día."""
    if not (settings.LAB_IA_SIMPLE_ACTIVA and settings.AGENT_IA_ACTIVA):
        return {"omitida": True, "motivo": "la IA está apagada", "generadas": 0, "errores": 0}
    from backend.api.services import ia_simple_laboratorio, laboratorio_pronosticos
    from backend.api.services.ai_client import AnalisisIAError

    generar = generar or ia_simple_laboratorio.generar_hipotesis
    hoy = _ahora(ahora).strftime("%Y-%m-%d")
    hechas_hoy = db.query(PronosticoExperimental).filter(PronosticoExperimental.variante == "ia_simple", PronosticoExperimental.creado_en.like(f"{hoy}%")).count()
    from backend.api.core import cuotas

    cupo = max(0, min(cuotas.valor("ia_hipotesis_ciclo"), cuotas.valor("ia_hipotesis_dia") - hechas_hoy))   # ajustables por quien administra (`core/cuotas.py`)
    if cupo == 0:
        return {"generadas": 0, "errores": 0, "cupo_agotado": True, "hechas_hoy": hechas_hoy}
    con_ia = {pid for (pid,) in db.query(PronosticoExperimental.partido_id).filter(PronosticoExperimental.variante == "ia_simple").all()}
    cubiertos = _candidatos_para_ia(db, _ahora(ahora))
    ahora_utc = _ahora(ahora)
    # un partido que ya empezó no se puede pronosticar (el laboratorio lo rechaza) y, si se elige, se queda en la lista y le quita el cupo a los que sí faltan (2026-11-23: 12 de 56 intentos)
    elegidos = [c for c in cubiertos if c.partido_id not in con_ia and not _ya_empezo(c.hora_kickoff, ahora_utc)][:cupo]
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
    if etapa == "bot":
        return await etapa_bot(db)
    if etapa == "analizar_ia":
        r = await etapa_analizar_ia(db)
        try:                                                  # la referencia de API-Football viaja con la etapa de la IA: son dos referencias sin peso
            r["api_football"] = await etapa_referencia_api(db)
        except Exception as exc:  # noqa: BLE001 — una referencia que falla no tumba la etapa
            log.warning("ciclo: la referencia de API-Football falló", exc_info=True)
            r["api_football"] = {"error": f"{type(exc).__name__}: {str(exc)[:100]}"}
        return r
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
    b = res.get("bot") or {}
    if b.get("errores") and not b.get("analizados"):
        problemas.append("el bot no pudo analizar ningún partido en este ciclo")
    i = res.get("analizar_ia") or {}
    if i.get("errores") and not i.get("generadas"):
        problemas.append("la IA no respondió en este ciclo")
    estado = "fallo" if any((r or {}).get("error") for r in res.values()) else "parcial" if problemas else "ok"
    return {"estado": estado, "problemas": problemas}


def texto_resumen(res: dict, evaluacion: dict, ahora_chile: str) -> str:
    d, p, i, v, b = (res.get(k) or {} for k in ("descubrir", "pronosticar", "analizar_ia", "verificar", "bot"))
    partes = [f"Ciclo de las {ahora_chile}: {d.get('partidos', 0)} partidos conocidos en {d.get('ligas', 0)} ligas",
              f"{p.get('registrados', 0)} pronósticos nuevos del modelo", f"{b.get('analizados', 0)} análisis del bot", f"{i.get('generadas', 0)} hipótesis de IA", f"{v.get('final', 0)} resultados verificados"]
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
