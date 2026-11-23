"""routers/ops.py — señales y eventos operativos para el coordinador y la pantalla «Sistema» (solo administradores).

- `GET /api/v1/ops/senales`: todo lo que el backend sabe de su salud (latido, trabajos, cola de verificación, cuotas restantes, fuentes, IA, modelo, disco). Solo lectura.
- `GET /api/v1/ops/eventos`: eventos abiertos y los últimos resueltos (los escribe el coordinador, proceso del agente).
- `POST /api/v1/ops/acciones/{accion}`: las acciones SEGURAS que el coordinador puede pedir sin permiso (reintentar la verificación, refrescar la salud de las fuentes,
  levantar el apartado de la IA). Lo que gasta cuota o cambia datos va por sus rutas con aprobación de quien opera el sistema.
"""
from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.core.auth_deps import requerir_admin
from backend.api.db.session import get_db
from backend.api.models.ops import OpsEvento
from backend.api.services import ai_client, modo_automatico, ops_senales, source_health, verificacion

router = APIRouter(prefix="/api/v1/ops", tags=["ops"])
ACCIONES_SEGURAS = ("reintentar-verificacion", "refrescar-fuentes", "limpiar-enfriamiento-ia")


def evento_a_dict(e: OpsEvento) -> dict:
    return {"id": e.id, "clave": e.clave, "nivel": e.nivel, "estado": e.estado, "titulo": e.titulo, "detalle": e.detalle, "veces": e.veces, "primera_vez": e.primera_vez,
            "ultima_vez": e.ultima_vez, "resuelto_en": e.resuelto_en, "accion": e.accion, "pendiente": e.pendiente, "decision": e.decision}


class CambioAutomatico(BaseModel):
    activo: bool
    motivo: str | None = Field(default=None, max_length=200)


@router.get("/automatico")
def automatico(_admin: dict = Depends(requerir_admin), db: Session = Depends(get_db)) -> dict:
    """El interruptor del modo automático, el recorrido por etapas y lo guardado en las últimas 24 h (solo administrador)."""
    return modo_automatico.estado_completo(db)


@router.post("/automatico")
def cambiar_automatico(cambio: CambioAutomatico, admin: dict = Depends(requerir_admin), db: Session = Depends(get_db)) -> dict:
    """Activa o pausa todos los trabajos programados que producen o gastan algo; la vigilancia sigue. No borra nada."""
    quien = str(admin.get("sub") or admin.get("username") or admin.get("user_id") or "admin")
    modo_automatico.fijar(db, cambio.activo, quien, cambio.motivo)
    return modo_automatico.estado_completo(db)


@router.get("/senales")
def senales(request: Request, _admin: dict = Depends(requerir_admin), db: Session = Depends(get_db)) -> dict:
    ap = getattr(request.app.state, "ap_scheduler", None)
    return ops_senales.recoger_senales(db, scheduler_corriendo=None if ap is None else bool(ap.running))


@router.get("/eventos")
def eventos(limite: int = 50, _admin: dict = Depends(requerir_admin), db: Session = Depends(get_db)) -> dict:
    limite = max(1, min(int(limite), 200))
    abiertos = db.query(OpsEvento).filter(OpsEvento.estado == "abierto").order_by(OpsEvento.ultima_vez.desc()).limit(limite).all()
    resueltos = db.query(OpsEvento).filter(OpsEvento.estado == "resuelto").order_by(OpsEvento.resuelto_en.desc()).limit(limite).all()
    return {"abiertos": [evento_a_dict(e) for e in abiertos], "resueltos": [evento_a_dict(e) for e in resueltos]}


@router.post("/acciones/{accion}")
async def accion_segura(accion: str, _admin: dict = Depends(requerir_admin), db: Session = Depends(get_db)) -> dict:
    if accion not in ACCIONES_SEGURAS:
        raise HTTPException(status_code=404, detail="acción desconocida o que exige aprobación")
    if accion == "limpiar-enfriamiento-ia":
        ai_client.reiniciar_enfriamientos()
        return {"ok": True, "accion": accion}
    async with httpx.AsyncClient() as client:
        if accion == "refrescar-fuentes":
            fuentes = await source_health.verificar_fuentes(db, client)
            return {"ok": True, "accion": accion, "saludables": sum(1 for f in fuentes if f.get("saludable")), "configuradas": sum(1 for f in fuentes if f.get("configurada"))}
        resumen = await verificacion.procesar_vencidas(db, client)
        return {"ok": True, "accion": accion, **resumen}
