"""routers/track_record.py — GET /api/v1/track-record, PÚBLICO (sin `requerir_admin`).

A diferencia de `GET /api/v1/admin/calibracion` (solo-admin, pensado para diagnóstico interno
del equipo), este endpoint es la pieza que le faltaba a Laplace según la investigación de
repos externos de esta sesión (ver `docs/arquitectura/INVESTIGACION_REPOS_BOTS_DEPORTIVOS_2026-
09.md`): un track record honesto, verificable, mostrado AFUERA — coherente con
`.claude/rules/product-philosophy.md` ("Laplace existe para ser distinto de la mayoría de bots
de predicciones deportivas... sistema honesto y técnico... métricas verificables"). Nunca
esconde una muestra chica ni un winrate malo — cada bloque trae su propio `confiable` +
`muestra_minima_requerida`, igual que `services/calibracion.py`.

Sin rate limit adicional ni auth — es de solo lectura, sin costo real de cómputo (unas pocas
queries agregadas), y es justamente el endpoint que se espera que se linkee/consulte desde
afuera (web, futuro canal público)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from backend.api.core.auth_deps import obtener_usuario_actual
from backend.api.core.rate_limit import limitar
from backend.api.db.session import get_db
from backend.api.services.backtesting import calcular_track_record

router = APIRouter(prefix="/api/v1", tags=["track-record"])


@router.get("/track-record")
@limitar("60/minute")
def track_record(request: Request, db: Session = Depends(get_db)) -> dict:
    """Métricas reales del motor (winrate del pick final, Brier score y RPS del módulo
    Poisson, volumen real de datos verificados) — mismo cálculo honesto que
    `GET /api/v1/admin/calibracion`, expuesto sin autenticación porque es justamente lo que se
    quiere mostrar públicamente (ver docstring del módulo)."""
    return calcular_track_record(db)


@router.get("/track-record/transparencia")
@limitar("30/minute")
def transparencia_publica(request: Request, db: Session = Depends(get_db)) -> dict:
    """MD-12: métricas del modelo propio con intervalo, curva riesgo-cobertura (MD-17) y rango plausible en sombra (MD-7). Público y de solo lectura."""
    from backend.api.services import transparencia

    return transparencia.calcular(db)


@router.get("/track-record/por-liga")
@limitar("30/minute")
def acierto_por_liga(request: Request, db: Session = Depends(get_db)) -> dict:
    """UI-6: acierto por liga con n e intervalo, «en vivo» e «histórico» por separado. Público y agregado: nunca devuelve partidos sueltos."""
    from backend.api.services import acierto_por_liga as servicio

    return servicio.por_liga(db)


@router.get("/track-record/por-dia")
@limitar("30/minute")
def acierto_por_dia(request: Request, dias: int = Query(30, ge=1, le=120), db: Session = Depends(get_db)) -> dict:
    """Aciertos por día de los últimos `dias` (en vivo): solo conteos agregados, nunca partidos sueltos. Público y de solo lectura."""
    from backend.api.services import acierto_por_liga as servicio

    return servicio.por_dia(db, dias=dias)


@router.get("/track-record/calibracion")
@limitar("30/minute")
def calibracion_publica(request: Request, db: Session = Depends(get_db)) -> dict:
    """UI-6: calibración (predicho frente a real por tramo) con n e intervalo, «en vivo» e «histórico» por separado. Público y agregado."""
    from backend.api.services import acierto_por_liga as servicio

    return servicio.calibracion(db)


@router.get("/track-record/pronosticos.csv")
@limitar("10/minute")
def pronosticos_csv(request: Request, db: Session = Depends(get_db), _usuario: dict = Depends(obtener_usuario_actual)) -> Response:
    """PEND-7: los últimos pronósticos del modelo propio ya verificados, en CSV. **Con sesión** (cualquier plan): lo público es agregado y no devuelve partidos sueltos. Sin cuotas, con tope de filas."""
    from backend.api.services import transparencia

    cuerpo = chr(0xFEFF) + transparencia.pronosticos_verificados_csv(db)   # con BOM: Excel en Windows lee bien las tildes
    return Response(content=cuerpo.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="laplace_pronosticos_verificados.csv"', "Cache-Control": "no-store"})

