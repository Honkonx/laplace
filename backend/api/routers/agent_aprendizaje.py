"""Rutas de feedback, aprendizaje (propuestas y políticas) y ejecuciones del agente (plan C, DT-6).

Se separaron de `routers/agent.py` para bajarlo de 400 líneas. Se registran sobre el MISMO router con `registrar(router)` en el mismo punto donde estaban, así que las rutas, sus ids y su orden no cambian.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from backend.api.core.auth_deps import obtener_usuario_actual
from backend.api.db.session import get_db
from backend.api.models.agent_runtime import AgentFeedback, AgentLearningProposal, AgentPolicyVersion, AgentRun
from backend.api.services.agent_learning import estadisticas_feedback
from backend.api.services.task_orchestrator import registrar_evento


class FeedbackInput(BaseModel):
    run_id: str | None = None
    rating: int = Field(ge=1, le=5)
    label: str | None = Field(default=None, max_length=64)
    comment: str | None = Field(default=None, max_length=2000)


class ProposalInput(BaseModel):
    scope: str = Field(default="usuario", pattern="^(usuario|global)$")
    topic_key: str = Field(min_length=1, max_length=255)
    proposal: dict


def _es_admin(usuario: dict) -> bool:
    return usuario.get("rol") == "admin"


def registrar(router: APIRouter) -> None:
    @router.post("/feedback")
    def feedback(body: FeedbackInput, usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
        if body.run_id:
            run = db.get(AgentRun, body.run_id)
            if run is None or run.user_id != usuario["sub"]:
                raise HTTPException(status_code=404, detail="Ejecución no encontrada")
        item = AgentFeedback(user_id=usuario["sub"], run_id=body.run_id, rating=body.rating, label=body.label, comment=body.comment, creado_en=datetime.now(timezone.utc).isoformat())
        db.add(item)
        db.commit()
        return {"id": item.id, "saved": True}


    @router.get("/learning/feedback-stats")
    def feedback_stats(usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
        """Agregado de feedback por herramienta y modo (solo administrador)."""
        if not _es_admin(usuario):
            raise HTTPException(status_code=403, detail="Solo el administrador puede consultar el aprendizaje")
        return estadisticas_feedback(db)


    @router.post("/learning/proposals")
    def crear_propuesta(body: ProposalInput, usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
        if body.scope == "global" and usuario.get("rol") != "admin":
            raise HTTPException(status_code=403, detail="Solo el administrador puede proponer cambios globales")
        item = AgentLearningProposal(id=str(uuid.uuid4()), created_by=usuario["sub"], scope=body.scope, topic_key=body.topic_key, proposal_json=json.dumps(body.proposal, ensure_ascii=False), status="pending", creado_en=datetime.now(timezone.utc).isoformat())
        db.add(item)
        db.commit()
        return {"id": item.id, "status": item.status, "saved": True}


    @router.get("/learning/proposals")
    def propuestas(usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
        query = db.query(AgentLearningProposal)
        if usuario.get("rol") != "admin":
            query = query.filter(AgentLearningProposal.created_by == usuario["sub"])
        items = query.order_by(AgentLearningProposal.creado_en.desc()).limit(100).all()
        return {"proposals": [{"id": x.id, "created_by": x.created_by, "scope": x.scope, "topic_key": x.topic_key, "proposal": json.loads(x.proposal_json), "status": x.status, "review_note": x.review_note, "created_at": x.creado_en, "reviewed_at": x.revisado_en} for x in items]}


    @router.post("/learning/proposals/{proposal_id}/review")
    def revisar_propuesta(proposal_id: str, status: str = Query(pattern="^(approved|rejected)$"), note: str | None = Query(default=None, max_length=2000), usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
        if usuario.get("rol") != "admin":
            raise HTTPException(status_code=403, detail="Solo el administrador puede revisar propuestas")
        item = db.get(AgentLearningProposal, proposal_id)
        if item is None or item.status != "pending":
            raise HTTPException(status_code=404, detail="Propuesta pendiente no encontrada")
        item.status = status
        item.review_note = note
        item.revisado_en = datetime.now(timezone.utc).isoformat()
        applied = False
        version_id = None
        if status == "approved":
            # `created_by` de una política de ámbito "usuario" es su DUEÑO (quien la propuso), no el admin que la
            # revisa: `politicas_activas` la aplica solo a ese usuario. Antes se guardaba al admin revisor, así que
            # la política regía para el admin y no para su autor, y reemplazaba la de otros usuarios con el mismo tema.
            # El revisor queda en el evento de auditoría.
            dueno = item.created_by if item.scope == "usuario" else usuario["sub"]
            previous = db.query(AgentPolicyVersion).filter(AgentPolicyVersion.scope == item.scope, AgentPolicyVersion.topic_key == item.topic_key, AgentPolicyVersion.status == "active")
            if item.scope == "usuario":
                previous = previous.filter(AgentPolicyVersion.created_by == dueno)
            previous = previous.all()
            for policy in previous:
                policy.status = "superseded"
                policy.deactivated_en = item.revisado_en
            last = db.query(AgentPolicyVersion).filter(AgentPolicyVersion.scope == item.scope, AgentPolicyVersion.topic_key == item.topic_key).order_by(AgentPolicyVersion.version.desc()).first()
            version = (last.version if last else 0) + 1
            version_id = str(uuid.uuid4())
            db.add(AgentPolicyVersion(id=version_id, scope=item.scope, topic_key=item.topic_key, version=version, status="active", content_json=item.proposal_json, created_by=dueno, created_en=item.revisado_en, activated_en=item.revisado_en))
            registrar_evento(usuario["sub"], "policy.approved", {"proposal_id": item.id, "scope": item.scope, "topic_key": item.topic_key, "owner": dueno})
            applied = True
        db.commit()
        return {"id": item.id, "status": item.status, "applied": applied, "policy_version_id": version_id, "message": "Propuesta revisada y versionada."}


    @router.get("/learning/policies")
    def politicas(usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
        query = db.query(AgentPolicyVersion)
        if usuario.get("rol") != "admin":
            query = query.filter(AgentPolicyVersion.scope == "usuario", AgentPolicyVersion.created_by == usuario["sub"])
        items = query.order_by(AgentPolicyVersion.topic_key, AgentPolicyVersion.version.desc()).limit(200).all()
        return {"policies": [{"id": x.id, "scope": x.scope, "topic_key": x.topic_key, "version": x.version, "status": x.status, "content": json.loads(x.content_json or "{}"), "created_by": x.created_by, "created_at": x.created_en, "activated_at": x.activated_en, "deactivated_at": x.deactivated_en} for x in items]}


    @router.post("/learning/policies/{policy_id}/rollback")
    def rollback_politica(policy_id: str, usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
        if usuario.get("rol") != "admin":
            raise HTTPException(status_code=403, detail="Solo el administrador puede revertir políticas")
        target = db.get(AgentPolicyVersion, policy_id)
        if target is None:
            raise HTTPException(status_code=404, detail="Versión de política no encontrada")
        now = datetime.now(timezone.utc).isoformat()
        active = db.query(AgentPolicyVersion).filter(AgentPolicyVersion.scope == target.scope, AgentPolicyVersion.topic_key == target.topic_key, AgentPolicyVersion.status == "active")
        if target.scope == "usuario":
            active = active.filter(AgentPolicyVersion.created_by == target.created_by)  # solo las del mismo dueño
        for item in active.all():
            item.status = "superseded"
            item.deactivated_en = now
        target.status = "active"
        target.activated_en = now
        target.deactivated_en = None
        db.commit()
        registrar_evento(usuario["sub"], "policy.rollback", {"policy_id": policy_id, "scope": target.scope, "topic_key": target.topic_key})
        return {"id": target.id, "version": target.version, "status": target.status, "rolled_back": True}


    @router.get("/runs")
    def runs(limit: int = Query(50, ge=1, le=200), usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
        items = db.query(AgentRun).filter(AgentRun.user_id == usuario["sub"]).order_by(AgentRun.creado_en.desc()).limit(limit).all()
        return {"runs": [{"id": x.id, "agent": x.agent_name, "status": x.status, "created_at": x.creado_en, "finished_at": x.terminado_en, "output": json.loads(x.output_json or "{}")} for x in items]}
