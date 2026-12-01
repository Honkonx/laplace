"""Contrato de catálogo para la web.

La SPA no debe interpretar feeds de proveedores. Esta capa entrega partidos estables, con
logos, filtros y una política visible de relevancia que comparte datos con app y bot.
"""
from __future__ import annotations

import logging
from collections import Counter
from datetime import date as _date, datetime, timedelta

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.api.db.session import get_db
from backend.api.models.partidos import PartidoDia
from backend.api.models.predicciones import CORTE_MOTOR_CON_PUERTA_CALIDAD, HistorialPrediccionWeb, PrediccionVarianteAgente, PronosticoExperimental
from backend.api.core.auth_deps import obtener_usuario_actual, obtener_usuario_opcional
from backend.api.core.rate_limit import limitar
from backend.api.core import horario
from backend.api.core.horario import fecha_chile
from backend.api.services import acierto_por_liga, ligas_ident
from backend.api.services.gateway import obtener_fixtures_cascada
from backend.api.services.top_picks import LIGAS_OK
from backend.api.db import recomendaciones_repo
from backend.api.db.partidos_repo import ESTADOS_TERMINADOS_REPO

log = logging.getLogger("laplace.web_catalog")

router = APIRouter(prefix="/api/v1/web", tags=["web-catalog"])

# Misma selección inicial que top_picks; el usuario puede abrir "todas" explícitamente.
PRIORITY_EXACT = frozenset({
    "la liga", "laliga", "serie a", "bundesliga", "ligue 1", "primeira liga",
    "uefa champions league", "uefa europa league", "copa libertadores", "mls", "liga mx",
    # Ligas hispanohablantes y de mayor interés (2026-10-07). Se comparan por el nombre BASE (sin la fase
    # tras los dos puntos: "Liga MX: Apertura" -> "liga mx"). Los nombres genéricos de varios países
    # ("Primera Division", "Premier League") siguen fuera: sin id canónico son ambiguos.
    "liga profesional", "liga profesional argentina", "primera a", "liga 1", "primera division de chile",
    "liga betplay", "brasileirao", "campeonato brasileiro serie a", "eredivisie", "super lig", "süper lig",
    "saudi professional league", "saudi pro league", "k league 1", "j1 league", "copa sudamericana",
    "conmebol sudamericana", "conmebol libertadores", "concacaf champions cup", "uefa conference league",
    "liga profesional de futbol", "primera division argentina",
})
PRIORITY_REJECTED = ("women", "femenil", "u17", "u19", "u20", "u21", "u23", "reserve", "reserves", "cup", "group",
                     "friendl", "youth", "juvenil", "amistoso")
FALLBACK_MAX = 30  # selección editorial acotada cuando el día no tiene ligas relevantes


@router.get("/top-picks")
@limitar("60/minute")
def top_picks_publicados(request: Request, date: str = Query(..., pattern=r"^\d{8}$"), db: Session = Depends(get_db)) -> dict:
    """Devuelve solamente picks ya guardados; jamás genera ni publica desde una lectura."""
    return {"date": date, "picks": recomendaciones_repo.leer_recomendaciones(db, date)}


def _nombre_base(name: str | None) -> str:
    """Nombre de la competición sin la fase ("Liga MX: Apertura" -> "liga mx"), en minúsculas y sin guiones."""
    base = (name or "").split(":", 1)[0]
    return " ".join(base.casefold().replace("-", " ").split())


def _is_priority(name: str | None, codigo: str | None = None) -> bool:
    """Competición relevante para el usuario. Por id canónico de API-Football (`LIGAS_OK`) cuando existe y,
    como las filas sin id son la mayoría, por nombre base. Excluye femenino, juveniles, reservas, copas
    menores, fases de grupos y amistosos."""
    normalized = _nombre_base(name)
    if any(term in normalized for term in PRIORITY_REJECTED):
        return False
    # "Premier League" sin país es ambiguo en los feeds de LiveScore. No se presenta como
    # relevante hasta que el proveedor nos entregue un ID canónico verificable.
    if codigo is not None and str(codigo) in {str(item) for item in LIGAS_OK}:
        return True
    return normalized in PRIORITY_EXACT


def _pronosticable(row: PartidoDia) -> bool:
    """El bot tiene modelo histórico para este partido (liga y equipos). Solo informa: las cuotas reales también bastan al analizar."""
    from backend.api.services import modelo_historico

    try:
        return bool(modelo_historico.validar_historico({"liga": row.liga_nombre or "", "local": row.local or "", "visitante": row.visitante or ""})[0])
    except Exception:  # noqa: BLE001 — un fallo del histórico nunca debe romper el catálogo
        log.debug("web_catalog: validación histórica falló", exc_info=True)
        return False


def _dia_de(row: PartidoDia) -> str:
    """El día del partido en Chile: el de su inicio UTC. La fecha guardada es la del proveedor (LiveScore agrupa por su propio día) y en 35 % de los partidos medidos difería; sin inicio se usa la guardada (`instantes-en-utc-y-hora-de-chile.md`)."""
    return fecha_chile(row.kick_off_utc) or row.fecha


def _fechas_vecinas(dia: str) -> list[str]:
    """El día pedido y los dos contiguos: un partido del 16 en Chile puede venir guardado con la fecha del 17 del proveedor."""
    d = _date.fromisoformat(dia)
    return [(d - timedelta(days=1)).isoformat(), dia, (d + timedelta(days=1)).isoformat()]


def _fixture(row: PartidoDia) -> dict:
    return {
        "pronosticable": _pronosticable(row),
        "id": row.match_id,
        "date": _dia_de(row),
        "kickoff": row.kick_off_utc or row.hora_chile,
        "status": row.status,
        "score": {"home": row.goles_local, "away": row.goles_visitante},
        "league": {"id": row.liga_slug or "otras", "name": ligas_ident.nombre_visible(row.liga_nombre or row.liga_slug or "Otras ligas", row.liga_pais), "country": row.liga_pais, "logo": row.liga_logo},
        "home": {"name": row.local or "Local", "logo": row.logo_local},
        "away": {"name": row.visitante or "Visitante", "logo": row.logo_visitante},
    }


@router.get("/history/accuracy")
def history_accuracy(usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
    """"Mis picks": acierto real de los pronósticos que consultó el usuario (solo partidos terminados con marcador)."""
    from backend.api.services.precision_usuario import calcular_precision_usuario

    return calcular_precision_usuario(db, usuario["sub"])


@router.get("/history")
def history(limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0), usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
    query = db.query(HistorialPrediccionWeb).filter(HistorialPrediccionWeb.user_id == usuario["sub"])
    total = query.count()
    rows = query.order_by(HistorialPrediccionWeb.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [{"id": row.id, "match_id": row.partido_id, "date": row.fecha, "league": row.liga, "home": row.local, "away": row.visitante, "pick": row.pick, "confidence": row.confianza, "created_at": row.creado_en} for row in rows]}


@router.get("/agent-predictions")
def agent_predictions(match_id: str | None = Query(None, max_length=255), limit: int = Query(30, ge=1, le=100), usuario: dict = Depends(obtener_usuario_actual), db: Session = Depends(get_db)) -> dict:
    """Variantes privadas del agente; nunca alimentan el consenso público por lectura."""
    query = db.query(PrediccionVarianteAgente).filter(PrediccionVarianteAgente.user_id == usuario["sub"])
    if match_id:
        query = query.filter(PrediccionVarianteAgente.partido_id == match_id)
    rows = query.order_by(PrediccionVarianteAgente.id.desc()).limit(limit).all()
    return {"items": [{"id": row.id, "match_id": row.partido_id, "date": row.fecha, "home": row.local, "away": row.visitante, "via": row.via, "pick": row.pick, "scoreline": row.marcador_probable, "confidence": row.confianza, "provider": row.proveedor, "model": row.modelo, "created_at": row.creado_en} for row in rows]}


# Las lecturas que el laboratorio guarda de cada partido ANTES de que se juegue (`pronosticos_experimentales`): quién la hizo, de qué tipo y en qué orden se muestran.
LECTURAS = {
    "laplace_modelo": ("Modelo propio de Laplace", "modelo", 0),
    "laplace_dc_ensamble": ("Ensamble Laplace + Dixon-Coles (en sombra)", "modelo", 1),
    "dixon_coles_historico": ("Dixon-Coles con el histórico", "modelo", 2),
    "dc_mas_mercado_historico": ("Dixon-Coles con las cuotas del mercado", "modelo", 3),
    "python_baseline": ("Bot: motor estadístico", "bot", 4),
    "python_plus_ia": ("Bot contrastado con la IA", "bot", 5),
    "ia_simple": ("IA: hipótesis (explica y contrasta, no calcula)", "ia", 6),
    "api_football_prediction": ("API-Football (referencia)", "referencia", 7),
    "bsd_catboost": ("BSD CatBoost (referencia)", "referencia", 8),
}


def _lado_del_pick(pick: str | None, local: str, visitante: str) -> str | None:
    """Normaliza el pick de cualquier fuente a local, empate o visitante (algunas guardan el nombre del equipo)."""
    p = (pick or "").strip().casefold()
    if p in {"local", "empate", "visitante"}:
        return p
    if p and p == (local or "").strip().casefold():
        return "local"
    if p and p == (visitante or "").strip().casefold():
        return "visitante"
    return None


@router.get("/partidos/{partido_id}/lecturas")
@limitar("60/minute")
def lecturas_de_partido(request: Request, partido_id: str, db: Session = Depends(get_db), usuario: dict | None = Depends(obtener_usuario_opcional)) -> dict:
    """Las lecturas guardadas de un partido (modelo, bot, IA y referencias) y cómo le fue a cada una contra el resultado real.

    Visibilidad (revisión de seguridad 2026-11-18): antes de que el partido termine, las lecturas son el pronóstico del producto, que se pide con sesión y cuota por plan (`/prediccion-web`); mostrarlas aquí
    sin sesión lo esquivaría. Por eso solo las ve un administrador; el público ve cuántas hay guardadas y, al terminar el partido, todas, para compararlas con el resultado. Las referencias de terceros
    (API-Football, BSD) no son públicas nunca: solo las ve un administrador. Sin lecturas devuelve la lista vacía (no se inventa ninguna)."""
    filas = db.query(PronosticoExperimental).filter(PronosticoExperimental.partido_id == partido_id).order_by(PronosticoExperimental.id.desc()).all()
    base = db.query(PartidoDia).filter(PartidoDia.match_id == partido_id).first()
    if base is None and not filas:
        raise HTTPException(status_code=404, detail="partido desconocido")
    ref = filas[0] if filas else None
    local = (base.local if base else ref.local) or ""
    visitante = (base.visitante if base else ref.visitante) or ""
    gl = base.goles_local if base and base.goles_local is not None else next((f.goles_local_real for f in filas if f.goles_local_real is not None), None)
    gv = base.goles_visitante if base and base.goles_visitante is not None else next((f.goles_visitante_real for f in filas if f.goles_visitante_real is not None), None)
    # Solo cuenta como terminado un partido en estado final (o ya verificado por el laboratorio): un partido en juego (1H, 2H, HT, SUSP) ya trae marcador parcial y eso no abre las lecturas ni se califica
    terminado = (base is not None and base.status in ESTADOS_TERMINADOS_REPO) or any(f.goles_local_real is not None for f in filas)
    if not terminado:
        gl = gv = None
    real = None if gl is None or gv is None else ("local" if gl > gv else "visitante" if gv > gl else "empate")
    vistas: set[str] = set()
    lecturas = []
    for f in filas:                         # la más reciente de cada fuente
        if f.variante in vistas or f.variante not in LECTURAS:
            continue
        vistas.add(f.variante)
        nombre, tipo, orden = LECTURAS[f.variante]
        lado = _lado_del_pick(f.pick, local, visitante)
        probs = None if None in (f.prob_local, f.prob_empate, f.prob_visitante) else {"local": f.prob_local, "empate": f.prob_empate, "visitante": f.prob_visitante}
        # Lo que el bot guardó con el motor anterior a la corrección (unidades del Poisson) se muestra rotulado y no cuenta como evidencia (`evidencia-historica-antes-de-promover.md`).
        motor_anterior = tipo == "bot" and bool(f.creado_en) and f.creado_en[:10] < CORTE_MOTOR_CON_PUERTA_CALIDAD
        lecturas.append({"codigo": f.variante, "nombre": nombre, "tipo": tipo, "orden": orden, "motor_anterior": motor_anterior, "probabilidades": probs, "pick": lado, "pick_texto": f.pick,
                         "goles_esperados": None if motor_anterior or f.goles_local_esperados is None or f.goles_visitante_esperados is None else {"local": f.goles_local_esperados, "visitante": f.goles_visitante_esperados},
                         "guardada_en": f.creado_en, "acerto": None if real is None or lado is None else lado == real, "log_loss": f.log_loss, "rps": f.rps})
    lecturas.sort(key=lambda x: x["orden"])
    es_admin = bool(usuario) and usuario.get("rol") == "admin"
    guardadas = len(lecturas)
    visibles = [x for x in lecturas if es_admin or x["tipo"] != "referencia"] if (es_admin or real is not None) else []
    return {"partido": {"id": partido_id, "fecha": base.fecha if base else ref.fecha_partido, "inicio_utc": (base.kick_off_utc if base else None) or (ref.hora_kickoff if ref else None),
                        "liga": (base.liga_nombre if base else ref.liga), "local": local, "visitante": visitante, "estado": base.status if base else None,
                        "goles": None if gl is None or gv is None else {"local": gl, "visitante": gv}},
            "resultado": real, "lecturas": visibles, "guardadas": guardadas, "restringido": len(visibles) < guardadas,
            "nota": "Cada lectura se guardó antes del partido. La IA da una hipótesis y nunca entra al consenso; las referencias son de terceros." }


@router.get("/fixtures/conteo")
@limitar("60/minute")
def conteo_por_dia(request: Request, desde: str = Query(..., pattern=r"^\d{8}$"), dias: int = Query(10, ge=1, le=14), db: Session = Depends(get_db)) -> dict:
    """Cuántos partidos hay por día (total y de ligas relevantes) desde `desde`, solo de lo que ya está en la caché: nunca consulta fuentes ni gasta cuota. Alimenta la tira de fechas."""
    try:
        inicio = datetime.strptime(desde, "%Y%m%d").date()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="fecha inválida") from exc
    dias_pedidos = [(inicio + timedelta(days=i)).isoformat() for i in range(dias)]
    # el proveedor guarda a veces la fecha del día contiguo: se lee un día antes y uno después y se reparte por el día real en Chile (`_dia_de`)
    leidas = [(inicio - timedelta(days=1)).isoformat(), *dias_pedidos, (inicio + timedelta(days=dias)).isoformat()]
    filas = db.query(PartidoDia).filter(PartidoDia.fecha.in_(leidas), PartidoDia.cache_invalidado == 0).all()
    total: Counter[str] = Counter()
    relevantes: Counter[str] = Counter()
    for fila in filas:
        dia = _dia_de(fila)
        total[dia] += 1
        if _is_priority(fila.liga_nombre, fila.liga_codigo):
            relevantes[dia] += 1
    return {"dias": [{"fecha": d, "total": total[d], "relevantes": relevantes[d]} for d in dias_pedidos]}


@router.get("/fixtures")
@limitar("60/minute")
async def fixtures(
    request: Request,
    date: str = Query(..., pattern=r"^\d{8}$"),
    scope: str = Query("priority", pattern="^(priority|all)$"),
    league: str | None = Query(None, max_length=120),
    q: str | None = Query(None, max_length=120),
    status: str | None = Query(None, max_length=40),
    limit: int = Query(40, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    db: Session = Depends(get_db),
) -> dict:
    # valida calendario sin convertir el endpoint en una consulta amplia accidental.
    datetime.strptime(date, "%Y%m%d")
    date_db = f"{date[:4]}-{date[4:6]}-{date[6:]}"
    # La web es un consumidor de primera clase: si la caché está vacía, activa la misma
    # cascada del bot. Antes dependía por error de que otro canal hubiese consultado primero.
    if not db.query(PartidoDia.match_id).filter(PartidoDia.fecha == date_db, PartidoDia.cache_invalidado == 0).first() and horario.dentro_de_la_ventana_de_fuentes(date_db):
        async with httpx.AsyncClient() as client:
            await obtener_fixtures_cascada(db, client, date)
    vecinas = _fechas_vecinas(date_db)
    query = db.query(PartidoDia).filter(PartidoDia.fecha.in_(vecinas), PartidoDia.cache_invalidado == 0)
    # Con búsqueda de texto se busca en TODAS las competiciones: filtrar antes por "relevantes" hacía que
    # buscar un equipo de una liga no destacada (p. ej. "Brann") devolviera 0 resultados.
    aplicar_relevancia = scope == "priority" and not q
    if league:
        query = query.filter(PartidoDia.liga_slug == league)
    if status:
        query = query.filter(PartidoDia.status == status)
    if q:
        term = f"%{q.strip()}%"
        query = query.filter(or_(PartidoDia.local.ilike(term), PartidoDia.visitante.ilike(term), PartidoDia.liga_nombre.ilike(term)))
    rows_candidatos = [row for row in query.order_by(PartidoDia.kick_off_utc.asc(), PartidoDia.hora_chile.asc()).all() if _dia_de(row) == date_db]
    if aplicar_relevancia:
        # El proveedor no garantiza slugs estables ni trae siempre el id de liga: se combina id y nombre base.
        rows_candidatos = [row for row in rows_candidatos if _is_priority(row.liga_nombre, row.liga_codigo)]
    total = len(rows_candidatos)
    # En fechas sin ligas prioritarias (por ejemplo, ventanas FIFA), mostrar una selección
    # editorial limitada en lugar de una pantalla vacía. La respuesta lo declara.
    effective_scope = scope
    if aplicar_relevancia and total == 0 and not league:
        query = db.query(PartidoDia).filter(PartidoDia.fecha.in_(vecinas), PartidoDia.cache_invalidado == 0)
        rows_candidatos = [
            row for row in query.order_by(PartidoDia.kick_off_utc.asc(), PartidoDia.hora_chile.asc()).all()
            if _dia_de(row) == date_db and not any(term in _nombre_base(row.liga_nombre) for term in PRIORITY_REJECTED)
        ][:FALLBACK_MAX]
        total = len(rows_candidatos)
        effective_scope = "fallback"
    rows = rows_candidatos[offset:offset + limit]
    del_dia = [row for row in db.query(PartidoDia).filter(PartidoDia.fecha.in_(vecinas), PartidoDia.cache_invalidado == 0).all() if _dia_de(row) == date_db]
    conteo = Counter((row.liga_slug, row.liga_nombre, row.liga_logo, row.liga_pais) for row in del_dia)
    all_leagues = sorted(((slug, name, logo, n, pais) for (slug, name, logo, pais), n in conteo.items()), key=lambda x: x[1] or "")
    try:
        muestras = acierto_por_liga.muestras_para(db, [(name or "", pais) for _, name, _, _, pais in all_leagues])
    except Exception as exc:  # noqa: BLE001 — la muestra es accesoria: sin ella el catálogo sale igual, pero se deja constancia
        log.warning("muestra por liga no disponible: %s", exc)
        muestras = {}
    return {
        "date": date,
        "scope": effective_scope,
        "total": total,
        "next_offset": offset + len(rows) if offset + len(rows) < total else None,
        "fixtures": [_fixture(row) for row in rows],
        "leagues": [{"id": slug or "otras", "name": ligas_ident.nombre_visible(name or slug or "Otras ligas", pais), "country": pais, "logo": logo, "count": count, "priority": _is_priority(name),
                     "muestra": muestras.get((name or "", pais))} for slug, name, logo, count, pais in all_leagues],
    }
