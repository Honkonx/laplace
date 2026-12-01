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


class CambioCuota(BaseModel):
    clave: str = Field(max_length=64)
    modo: str = Field(max_length=16)                         # limite | sin_limite | defecto (quita el ajuste)
    valor: int | None = Field(default=None, ge=0, le=1_000_000)
    confirmar_sin_limite: bool = False


@router.get("/cuotas")
def ver_cuotas(_admin: dict = Depends(requerir_admin), db: Session = Depends(get_db)) -> dict:
    """Los topes de consumo de las fuentes (los que quien administra puede ajustar), con lo gastado hoy. Solo lectura: no hace peticiones."""
    from backend.api.services import cuotas_admin

    return cuotas_admin.estado_completo(db)


@router.post("/cuotas")
def cambiar_cuota(cambio: CambioCuota, admin: dict = Depends(requerir_admin), db: Session = Depends(get_db)) -> dict:
    """Ajusta un tope («N por día» o «sin límite», este último con confirmación) o lo restablece (`modo: defecto`). Vale en el siguiente trabajo, sin reiniciar."""
    from backend.api.services import cuotas_admin

    quien = str(admin.get("sub") or admin.get("username") or admin.get("user_id") or "admin")
    try:
        cuotas_admin.fijar(db, cambio.clave, cambio.modo, cambio.valor, quien, cambio.confirmar_sin_limite)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"no existe el tope {cambio.clave!r}") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return cuotas_admin.estado_completo(db)


@router.get("/informe-diario")
def informe_diario_del_dia(fecha: str | None = None, _admin: dict = Depends(requerir_admin), db: Session = Depends(get_db)) -> dict:
    """El informe comparativo de un día (hoy en Chile si no se pide otro): lo mismo que se manda por Telegram a las 21:30."""
    import re
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from backend.api.services import informe_diario

    if fecha is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
        raise HTTPException(status_code=422, detail="la fecha debe ser AAAA-MM-DD")
    dia = fecha or datetime.now(ZoneInfo("America/Santiago")).strftime("%Y-%m-%d")
    informe = informe_diario.generar(db, dia)
    return {"informe": informe, "texto": informe_diario.texto(informe)}


@router.get("/automatico")
def automatico(_admin: dict = Depends(requerir_admin), db: Session = Depends(get_db)) -> dict:
    """El interruptor del modo automático, el recorrido por etapas y lo guardado en las últimas 24 h (solo administrador)."""
    return modo_automatico.estado_completo(db)


@router.post("/automatico")
def cambiar_automatico(request: Request, cambio: CambioAutomatico, admin: dict = Depends(requerir_admin), db: Session = Depends(get_db)) -> dict:
    """Activa o pausa todos los trabajos programados que producen o gastan algo; la vigilancia sigue. No borra nada.

    Al reanudar desde la pausa se programa de inmediato una puesta al día (la recuperación de lo que hoy no corrió y un ciclo del agente) y la respuesta dice cuáles (`puesta_al_dia`)."""
    quien = str(admin.get("sub") or admin.get("username") or admin.get("user_id") or "admin")
    estaba_activo = modo_automatico.esta_activo(db)
    modo_automatico.fijar(db, cambio.activo, quien, cambio.motivo)
    programados: list[str] = []
    ap = getattr(request.app.state, "ap_scheduler", None)
    if cambio.activo and not estaba_activo and ap is not None:
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo

        from backend.api import main as principal

        ahora = datetime.now(ZoneInfo("America/Santiago"))
        for identificador, funcion, segundos in (("reanudar_recuperacion", principal._job_recuperar_perdidos, 3), ("reanudar_ciclo", principal._job_ciclo_agente, 20)):
            ap.add_job(funcion, "date", run_date=ahora + timedelta(seconds=segundos), id=identificador, replace_existing=True)
            programados.append(identificador)
    return {**modo_automatico.estado_completo(db), "puesta_al_dia": programados}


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
