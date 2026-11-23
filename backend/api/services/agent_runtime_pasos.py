"""services/agent_runtime_pasos.py — el contexto y el estado de un turno del agente y los pasos que no dependen de nada que las pruebas parcheen.

Sale de `agent_runtime.py` (plan D, PEND-6) para acercarlo a las 400 líneas; `agent_runtime.py` reimporta estos nombres y conserva los pasos cuyas dependencias parchean las pruebas.
"""
from __future__ import annotations

from backend.api.models.agent_runtime import AgentMemory, AgentMessage, AgentRun, AgentSession, AgentTask, AgentToolInvocation
from backend.api.services import agent_tools_extra
from backend.api.services.agent_runtime_memoria import _ahora
from backend.api.services.agent_runtime_reglas import _partido_desde_mensaje, _texto_normalizado
from backend.api.services.agent_sesiones import resumen_para_retomar
from dataclasses import dataclass
from sqlalchemy.orm import Session
import json
import re
import uuid


def _sesion(db: Session, user_id: str, session_id: str | None, channel: str) -> AgentSession:
    if session_id:
        encontrada = db.get(AgentSession, session_id)
        if encontrada and encontrada.user_id == user_id:
            return encontrada
    ahora = _ahora()
    nueva = AgentSession(id=str(uuid.uuid4()), user_id=user_id, channel=channel, status="active", creado_en=ahora, actualizado_en=ahora)
    db.add(nueva)
    db.flush()
    return nueva


def _eleccion_prediccion_pendiente(db: Session, sesion: AgentSession, mensaje: str) -> str | None:
    """Resuelve una elección breve tras una consulta `Equipo A vs Equipo B` ambigua."""
    choice = _texto_normalizado(mensaje).strip().strip(".")
    if choice not in {"bot", "prediccion bot", "ia", "solo ia", "prediccion ia", "prediccion solo ia"}:
        return None
    anterior = db.query(AgentMessage).filter(AgentMessage.session_id == sesion.id, AgentMessage.role == "user").order_by(AgentMessage.id.desc()).first()
    partido = _partido_desde_mensaje(anterior.content) if anterior is not None else None
    if partido is None:
        return None
    via = "solo IA" if "ia" in choice else "bot"
    fecha = " mañana" if re.search(r"mañana|manana", anterior.content, re.I) else ""
    return f"predicción {via} {partido[0]} vs {partido[1]}{fecha}"


@dataclass
class _Contexto:
    """Lo que no cambia durante un turno del agente (plan C, DT-1)."""
    db: Session
    user_id: str
    mensaje: str
    mensaje_enrutado: str
    mensaje_para_router: str
    es_admin: bool
    usar_ia: bool
    sports_authorization: str | None
    sesion: AgentSession
    incognito: bool
    channel: str
    politicas: list
    historial: list
    ahora: str


@dataclass
class _Turno:
    """Lo que se va decidiendo durante un turno: la respuesta, cómo se produjo y qué herramienta la dio."""
    respuesta: str = ""
    modo: str = ""
    herramienta: str | None = None
    herramienta_inicial: str | None = None
    fallo_herramienta: bool = False
    ia_degradada: bool = False
    resumen_prediccion: dict | None = None
    liga_consulta: str = ""
    prediccion_solo_ia: bool = False
    raw_ia: str | None = None


def _iniciar_turno(c: _Contexto, t: _Turno):
    """Marca la herramienta inicial y resuelve el caso de la predicción solo IA antes de ejecutar nada."""
    usar_ia = c.usar_ia
    respuesta, modo, herramienta, herramienta_inicial, fallo_herramienta, ia_degradada, resumen_prediccion, liga_consulta, prediccion_solo_ia, raw_ia = t.respuesta, t.modo, t.herramienta, t.herramienta_inicial, t.fallo_herramienta, t.ia_degradada, t.resumen_prediccion, t.liga_consulta, t.prediccion_solo_ia, t.raw_ia
    herramienta_inicial = herramienta
    raw_ia: str | None = None
    fallo_herramienta = False
    ia_degradada = False
    resumen_prediccion: dict | None = None
    liga_consulta = ""
    prediccion_solo_ia = herramienta == "agent.ai_prediction"
    if prediccion_solo_ia and not usar_ia:
        respuesta = "La predicción solo IA es experimental. Activa «Permitir IA en este turno» o pide «predicción bot Equipo A vs Equipo B» para usar el motor estadístico."
        modo = "reglas"
    elif prediccion_solo_ia:
        respuesta = "Prepararé una hipótesis experimental solo IA. No sustituye el análisis estadístico del bot y quedará identificada como IA."
    t.respuesta, t.modo, t.herramienta_inicial, t.fallo_herramienta, t.ia_degradada, t.resumen_prediccion, t.liga_consulta, t.prediccion_solo_ia, t.raw_ia = respuesta, modo, herramienta_inicial, fallo_herramienta, ia_degradada, resumen_prediccion, liga_consulta, prediccion_solo_ia, raw_ia


async def _herramientas_de_cuenta(c: _Contexto, t: _Turno):
    """Resultados recientes, comparación de equipos, retomar, tareas y memoria."""
    db, user_id, mensaje, mensaje_para_router, sesion = c.db, c.user_id, c.mensaje, c.mensaje_para_router, c.sesion
    respuesta, herramienta = t.respuesta, t.herramienta
    if herramienta == "sports.recent_results":
        equipo = agent_tools_extra.equipo_de_resultados(_texto_normalizado(mensaje_para_router)) or ""
        respuesta = agent_tools_extra.resultados_recientes(db, equipo)["texto"]
    elif herramienta == "knowledge.compare_teams":
        par = agent_tools_extra.equipos_a_comparar(_texto_normalizado(mensaje_para_router))
        respuesta = agent_tools_extra.comparar_perfiles(*par)["texto"] if par else "Dime los dos equipos: «compara el perfil de Boca y River»."
    elif herramienta == "agent.resume":
        respuesta = resumen_para_retomar(db, user_id, sesion.id, mensaje)
    elif herramienta == "agent.tasks":
        tareas = db.query(AgentTask).filter(AgentTask.user_id == user_id).order_by(AgentTask.creado_en.desc()).limit(5).all()
        if tareas:
            resumen = "; ".join(f"{item.kind}: {item.status}" for item in tareas)
            respuesta = f"Tus últimas {len(tareas)} tareas: {resumen}."
        else:
            respuesta = "Todavía no tienes tareas persistidas. Puedes programar una desde la futura vista de tareas o pedir una acción compatible en el chat."
    elif herramienta == "agent.memory":
        recuerdos = db.query(AgentMemory).filter(AgentMemory.owner_id == user_id, AgentMemory.activo == 1, AgentMemory.sensibilidad == "normal").order_by(AgentMemory.actualizado_en.desc()).limit(5).all()
        if recuerdos:
            resumen = "; ".join(f"{item.topic_key}: {item.content[:80]}" for item in recuerdos)
            respuesta = f"Tus recuerdos recientes: {resumen}."
        else:
            respuesta = "Aún no tengo recuerdos personales guardados para esta cuenta. Los recuerdos se guardan solo dentro de tu perfil."
    t.respuesta = respuesta


def _cerrar_turno(c: _Contexto, t: _Turno) -> dict:
    """Auditoría de la herramienta, mensajes, ejecución y sesión; en incógnito no se guarda el contenido."""
    db, user_id, mensaje, mensaje_enrutado, usar_ia, sesion, incognito, channel, ahora = c.db, c.user_id, c.mensaje, c.mensaje_enrutado, c.usar_ia, c.sesion, c.incognito, c.channel, c.ahora
    respuesta, modo, herramienta, herramienta_inicial, fallo_herramienta, ia_degradada, raw_ia = t.respuesta, t.modo, t.herramienta, t.herramienta_inicial, t.fallo_herramienta, t.ia_degradada, t.raw_ia
    if herramienta_inicial:  # auditoría de cada herramienta pedida desde el chat o Telegram (MA-06)
        ahora_audit = _ahora()
        db.add(AgentToolInvocation(id=str(uuid.uuid4()), user_id=user_id, tool_name=herramienta_inicial[:100], status="failed" if fallo_herramienta else "succeeded",
                                   input_json=json.dumps({"canal": channel, "sesion": sesion.id, "mensaje": mensaje[:200]}, ensure_ascii=False),
                                   output_json=json.dumps({"modo": modo[:60]}, ensure_ascii=False), creado_en=ahora_audit, terminado_en=ahora_audit))
    db.add(AgentMessage(session_id=sesion.id, user_id=user_id, role="assistant", content=respuesta, modo=modo[:32], herramienta=herramienta, creado_en=_ahora()))
    run_id = str(uuid.uuid4())
    estado = "failed" if fallo_herramienta else "partial" if ia_degradada else "succeeded"
    db.add(AgentRun(id=run_id, session_id=sesion.id, user_id=user_id, status=estado, input_json=json.dumps({"message": mensaje, "routed_message": mensaje_enrutado, "usar_ia": usar_ia}), output_json=json.dumps({"mode": modo, "tool": herramienta, "raw_ia": raw_ia, "tool_failed": fallo_herramienta}, ensure_ascii=False), creado_en=ahora, terminado_en=_ahora()))
    sesion.actualizado_en = _ahora()
    if not sesion.title:
        sesion.title = mensaje.strip()[:80]
    if incognito:  # MA-41: no se guarda el CONTENIDO (mensajes, ejecución, sesión, memoria); la auditoría de la herramienta sí, sin texto ni sesión (revisión de seguridad 2026-11-11)
        db.rollback()
        if herramienta_inicial:
            ahora_audit = _ahora()
            db.add(AgentToolInvocation(id=str(uuid.uuid4()), user_id=user_id, tool_name=herramienta_inicial[:100], status="failed" if fallo_herramienta else "succeeded",
                                       input_json=json.dumps({"canal": channel, "incognito": True}), output_json=json.dumps({"modo": modo[:60]}, ensure_ascii=False), creado_en=ahora_audit, terminado_en=ahora_audit))
            db.commit()
        return {"session_id": None, "run_id": None, "respuesta": respuesta, "modo": modo, "herramienta": herramienta, "incognito": True}
    db.commit()
    return {"session_id": sesion.id, "run_id": run_id, "respuesta": respuesta, "modo": modo, "herramienta": herramienta}
