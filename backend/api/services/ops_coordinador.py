"""ops_coordinador.py — el coordinador que vigila al bot y al modelo desde el proceso del agente y le avisa a quien opera el sistema.

Decide con REGLAS en código, no con una IA: una IA no decide si una cuota se acabó. Cada ciclo:
1. pide las señales al backend (`GET /api/v1/ops/senales`); si el backend no contesta, eso mismo es la señal crítica `backend_vivo`;
2. `evaluar` las convierte en hallazgos (clave, nivel, texto, acción posible);
3. `aplicar` abre, actualiza o resuelve eventos (`ops_eventos`) sin duplicar y sin resolver por un parpadeo (2 ciclos sanos);
4. las acciones SEGURAS se ejecutan solas (con enfriamiento y registro); las que gastan cuota o cambian datos quedan «pendientes» y se piden con botones Sí/No;
5. se avisa por Telegram: lo crítico al instante (también de noche), los avisos agrupados y solo de día, y un «volvió a la normalidad» al resolverse.
Todo lo externo (backend, Telegram, el reloj) entra por parámetros: así se ensaya cualquier fallo sin tocar nada real.
"""
from __future__ import annotations

import asyncio
import html
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from backend.api.core.config import settings
from backend.api.core.horario import a_texto_utc, a_utc
from backend.api.core.tiempo import utc_ahora
from backend.api.models.ops import OpsEvento

log = logging.getLogger("laplace.ops_coordinador")

# Un solo sondeo fallido no es «backend caído»: el 2026-11-23, 3 de 5 avisos críticos en Windows fueron de un único sondeo y el planificador no se detuvo.
SONDEOS_ANTES_DE_DAR_POR_CAIDO = 2
PAUSA_ENTRE_SONDEOS_S = 3.0

TZ_CHILE = ZoneInfo("America/Santiago")
CICLOS_SANOS_PARA_RESOLVER = 2
REPETIR_CRITICO_H = 6
REPETIR_AVISO_H = 24
ENFRIAMIENTO_ACCION_MIN = 30
VENCE_PERMISO_H = 12
JOBS_CRITICOS = ("verificar_partidos", "wfe_resultados")
RESULTADOS_FUENTES = ("livescore6", "bsd", "api-football")
NIVEL = {"critico": 3, "aviso": 2, "info": 1}
ICONO = {"critico": "🔴", "aviso": "🟡", "info": "ℹ️"}

# Acciones y su ruta en el backend. Seguras = sin permiso; con permiso = gastan cuota o cambian datos (lo decide quien opera el sistema).
RUTAS = {
    "reintentar-verificacion": "/api/v1/ops/acciones/reintentar-verificacion", "refrescar-fuentes": "/api/v1/ops/acciones/refrescar-fuentes",
    "limpiar-enfriamiento-ia": "/api/v1/ops/acciones/limpiar-enfriamiento-ia",
    "colectar-resultados": "/api/v1/scheduler/colectar-resultados", "reajustar-modelos": "/api/v1/scheduler/reajustar-modelos",
}
SEGURAS = ("reintentar-verificacion", "refrescar-fuentes", "limpiar-enfriamiento-ia")
CON_PERMISO = ("colectar-resultados", "reajustar-modelos")
DESCRIPCION = {"colectar-resultados": "traer los resultados de ayer y hoy (gasta peticiones de LiveScore)", "reajustar-modelos": "reajustar los modelos con los resultados nuevos"}

PedirSenales = Callable[[], Awaitable[dict | None]]
EjecutarAccion = Callable[[str], Awaitable[dict]]
Enviar = Callable[[str, list[tuple[str, str]] | None], Awaitable[bool]]


@dataclass(frozen=True)
class Hallazgo:
    clave: str
    nivel: str
    titulo: str
    detalle: str = ""
    accion_segura: str | None = None
    accion_con_permiso: str | None = None


# ───────────────────────────────────────────────────────────── 1. de las señales a los hallazgos
def _hace(minutos: int | None) -> str:
    """«hace 47 días», «hace 3 h», «hace 12 min»: los minutos crudos (67905) no se leen de un vistazo."""
    if minutos is None:
        return "nunca"
    if minutos >= 2880:
        return f"hace {minutos // 1440} días"
    if minutos >= 120:
        return f"hace {minutos // 60} h"
    return f"hace {minutos} min"


def evaluar(senales: dict | None) -> list[Hallazgo]:
    """Convierte las señales del backend en hallazgos. Función pura: misma entrada, mismos hallazgos."""
    if senales is None:
        return [Hallazgo("backend_vivo", "critico", "El backend no responde", "No contesta las señales; puede estar caído o congelado.")]
    if senales.get("_acceso"):
        return [Hallazgo("ops_acceso", "aviso", "El coordinador no puede leer las señales", f"El backend respondió {senales['_acceso']}: revisa la clave de servicio del agente.")]
    h: list[Hallazgo] = []
    edad = (senales.get("latido") or {}).get("edad_s")
    if edad is None or edad > settings.OPS_LATIDO_MAX_S:
        h.append(Hallazgo("backend_latido", "critico", "El backend no manda latido", "Responde, pero su latido de cada minuto no avanza: el planificador puede estar detenido."))
    if not (senales.get("esquema") or {}).get("al_dia", True):
        h.append(Hallazgo("esquema", "aviso", "La base no está al día de migración", "Aplica `alembic upgrade head`."))
    if (senales.get("scheduler") or {}).get("corriendo") is False:
        h.append(Hallazgo("scheduler", "critico", "El planificador no corre", "Ningún trabajo automático se ejecuta."))
    pausa = senales.get("automatico") or {}
    pausado = pausa.get("activo") is False
    if pausado:   # en pausa a propósito: se avisa de la pausa, no de «trabajos atrasados»
        quien = pausa.get("cambiado_por") or "un administrador"
        h.append(Hallazgo("automatico_pausado", "aviso", "El modo automático está en pausa", f"Lo pausó {quien} el {str(pausa.get('cambiado_en') or '?')[:16].replace('T', ' ')} UTC; no se pronostica ni se verifica hasta reanudarlo."))
    for t in [] if pausado else (senales.get("scheduler") or {}).get("trabajos", []):
        if t.get("atrasado") and t.get("estado") != "nunca":
            critico = t["nombre"] in JOBS_CRITICOS
            h.append(Hallazgo(f"trabajo:{t['nombre']}", "critico" if critico else "aviso", f"Trabajo atrasado: {t['nombre']}", f"Último éxito {_hace(t.get('edad_minutos'))}.",
                              accion_segura="reintentar-verificacion" if t["nombre"] == "verificar_partidos" else None))
    v = senales.get("verificacion") or {}
    atrasadas = 0 if pausado else int(v.get("atrasadas") or 0)
    if atrasadas >= settings.OPS_ATRASADAS_AVISO:
        critico = atrasadas >= settings.OPS_ATRASADAS_CRITICO
        h.append(Hallazgo("verificacion_atrasada", "critico" if critico else "aviso", f"{atrasadas} verificaciones atrasadas", "Pronósticos con el partido terminado y sin resultado guardado.",
                          accion_segura="reintentar-verificacion", accion_con_permiso="colectar-resultados" if critico else None))
    for nombre, c in (senales.get("cuotas") or {}).items():
        pct, restante = c.get("pct_restante"), c.get("restante")
        if pct is None and c.get("limite"):
            pct = (restante or 0) / c["limite"]
        if c.get("agotada") or restante == 0 or (pct is not None and pct <= settings.OPS_CUOTA_CRITICO):
            h.append(Hallazgo(f"cuota:{nombre}", "critico", f"Cuota agotada o casi: {nombre}", f"Quedan {restante} peticiones" + (f" de {c['limite']}" if c.get("limite") else "") + "."))
        elif pct is not None and pct <= settings.OPS_CUOTA_AVISO:
            h.append(Hallazgo(f"cuota:{nombre}", "aviso", f"Cuota baja: {nombre}", f"Quedan {restante} de {c.get('limite')} peticiones ({round(pct * 100)} %)."))
    fuentes = [f for f in senales.get("fuentes", []) if f.get("configurada")]
    caidas = [f for f in fuentes if not f.get("saludable")]
    for f in caidas:
        h.append(Hallazgo(f"fuente:{f['fuente']}", "aviso", f"Fuente caída: {f['fuente']}", str(f.get("detalle") or "no respondió bien en la última prueba")[:120], accion_segura="refrescar-fuentes"))
    de_resultados = [f for f in fuentes if f["fuente"] in RESULTADOS_FUENTES]
    if de_resultados and all(not f.get("saludable") for f in de_resultados):
        h.append(Hallazgo("sin_fuentes_de_resultados", "critico", "Ninguna fuente de resultados responde", "No se pueden verificar los pronósticos hasta que vuelva alguna."))
    for nombre, estado in (senales.get("breakers") or {}).items():
        if str(estado).lower() in ("open", "abierto"):
            h.append(Hallazgo(f"breaker:{nombre}", "aviso", f"Circuito abierto: {nombre}", "Varios fallos seguidos; se reintenta solo tras unos minutos."))
    for proveedor, seg in ((senales.get("ia") or {}).get("fuera") or {}).items():
        h.append(Hallazgo(f"ia:{proveedor}", "aviso", f"IA apartada: {proveedor}", f"Clave inválida o sin crédito; se reintenta en {max(int(seg), 0) // 60} min.", accion_segura=None))
    modelo = senales.get("modelo") or {}
    if (modelo.get("cadena") or {}).get("ok") is False:
        h.append(Hallazgo("modelo_cadena", "critico", "La cadena de sellos del modelo está rota", str((modelo["cadena"]).get("detalle") or "")[:120]))
    if (modelo.get("deriva") or {}).get("alarma"):
        h.append(Hallazgo("modelo_deriva", "aviso", "El modelo se desvía de lo habitual", f"PSI {(modelo['deriva']).get('psi')}.", accion_con_permiso="reajustar-modelos"))
    ciclo = senales.get("ciclo")
    if ciclo and not pausado:
        if ciclo.get("estado") == "fallo":
            h.append(Hallazgo("ciclo_agente", "critico", "El ciclo del agente falló", "; ".join(ciclo.get("problemas") or [])[:240] or "Una o más etapas dieron error."))
        elif ciclo.get("estado") == "parcial":
            h.append(Hallazgo("ciclo_agente", "aviso", "El ciclo del agente vio problemas", "; ".join(ciclo.get("problemas") or [])[:240]))
        elif (ciclo.get("edad_min") or 0) >= settings.AGENTE_CICLO_MAX_SIN_CICLO_MIN:
            h.append(Hallazgo("ciclo_agente_parado", "aviso", "El agente no completa ciclos", f"El último fue {_hace(ciclo.get('edad_min'))}."))
    rv = modelo.get("rps_vivo") or {}
    if rv.get("alarma"):
        h.append(Hallazgo("modelo_rps_vivo", "aviso", "El acierto en vivo empeoró frente al histórico", f"RPS {rv.get('rps_vivo')} contra {rv.get('rps_historico')} (+{rv.get('diferencia')}) en {rv.get('n')} casos."))
    libre = (senales.get("recursos") or {}).get("disco_libre_gb")
    if libre is not None:
        if libre <= settings.OPS_DISCO_CRITICO_GB:
            h.append(Hallazgo("disco", "critico", "Casi sin espacio en disco", f"Quedan {libre} GB."))
        elif libre <= settings.OPS_DISCO_AVISO_GB:
            h.append(Hallazgo("disco", "aviso", "Poco espacio en disco", f"Quedan {libre} GB."))
    return h


# ───────────────────────────────────────────────────────────── 2. eventos
def _ahora(ahora: datetime | None) -> datetime:
    return ahora or utc_ahora().replace(tzinfo=None)


def aplicar(db: Session, hallazgos: list[Hallazgo], ahora: datetime | None = None) -> list[OpsEvento]:
    """Abre, actualiza o resuelve eventos. Devuelve los recién resueltos (para avisar la recuperación)."""
    ahora_txt = a_texto_utc(_ahora(ahora))
    abiertos = {e.clave: e for e in db.query(OpsEvento).filter(OpsEvento.estado == "abierto").all()}
    vistos = {h.clave for h in hallazgos}
    for h in hallazgos:
        e = abiertos.get(h.clave)
        if e is None:
            db.add(OpsEvento(clave=h.clave, nivel=h.nivel, estado="abierto", titulo=h.titulo, detalle=h.detalle, veces=1, sanos=0, primera_vez=ahora_txt, ultima_vez=ahora_txt))
        else:
            e.veces, e.sanos, e.ultima_vez, e.titulo, e.detalle = e.veces + 1, 0, ahora_txt, h.titulo, h.detalle
            if NIVEL[h.nivel] > NIVEL[e.nivel]:
                e.nivel = h.nivel      # escala: si estaba como aviso y ahora es crítico, se vuelve a avisar
    resueltos = []
    for clave, e in abiertos.items():
        if clave in vistos:
            continue
        e.sanos += 1
        if e.sanos >= CICLOS_SANOS_PARA_RESOLVER:
            e.estado, e.resuelto_en, e.pendiente = "resuelto", ahora_txt, None
            resueltos.append(e)
    db.commit()
    return resueltos


# ───────────────────────────────────────────────────────────── 3. acciones
async def ejecutar_acciones(db: Session, hallazgos: list[Hallazgo], ejecutar: EjecutarAccion, ahora: datetime | None = None) -> list[str]:
    """Acciones seguras (solas, con enfriamiento) y marca las que esperan permiso. Devuelve las líneas de lo hecho."""
    ahora = _ahora(ahora)
    hechas: list[str] = []
    for h in hallazgos:
        e = db.query(OpsEvento).filter(OpsEvento.clave == h.clave, OpsEvento.estado == "abierto").first()
        if e is None:
            continue
        if h.accion_segura:
            reciente = a_utc(e.accion_en) is not None and ahora - a_utc(e.accion_en) < timedelta(minutes=ENFRIAMIENTO_ACCION_MIN)
            if not reciente:
                try:
                    r = await ejecutar(h.accion_segura)
                    e.accion = f"{h.accion_segura}: {'ok' if r.get('ok', True) else 'falló'}"
                except Exception as exc:  # noqa: BLE001 — una acción fallida no detiene al coordinador
                    log.warning("ejecutar_acciones: error ignorado a propósito (el flujo sigue)", exc_info=True)
                    e.accion = f"{h.accion_segura}: falló ({type(exc).__name__})"
                e.accion_en = a_texto_utc(ahora)
                hechas.append(f"{h.clave} → {e.accion}")
        if h.accion_con_permiso and e.pendiente is None and e.decision is None:
            e.pendiente = h.accion_con_permiso
    db.commit()
    return hechas


async def decidir(db: Session, evento_id: int, decision: str, ejecutar: EjecutarAccion, ahora: datetime | None = None) -> str:
    """Respuesta de quien opera a una acción pendiente (`si` o `no`). Idempotente: un doble clic no ejecuta dos veces."""
    e = db.get(OpsEvento, evento_id)
    if e is None or e.pendiente is None:
        return "Esa decisión ya se tomó o venció."
    accion = e.pendiente
    e.pendiente = None
    if decision != "si":
        e.decision, e.accion = "no", f"{accion}: se respondió que no"
        db.commit()
        return "Entendido, no hago nada."
    try:
        r = await ejecutar(accion)
        e.accion, e.decision = f"{accion}: {'ok' if r.get('ok', True) else 'falló'} (con tu permiso)", "si"
    except Exception as exc:  # noqa: BLE001
        log.warning("decidir: error ignorado a propósito (el flujo sigue)", exc_info=True)
        e.accion, e.decision = f"{accion}: falló ({type(exc).__name__})", "si"
    e.accion_en = a_texto_utc(_ahora(ahora))
    db.commit()
    return f"Hecho: {e.accion}"


def vencer_permisos(db: Session, ahora: datetime | None = None) -> int:
    ahora = _ahora(ahora)
    n = 0
    for e in db.query(OpsEvento).filter(OpsEvento.pendiente.isnot(None)).all():
        desde = a_utc(e.avisado_en) or a_utc(e.ultima_vez)
        if desde and ahora - desde >= timedelta(hours=VENCE_PERMISO_H):
            e.pendiente, e.decision, n = None, "vencida", n + 1
    db.commit()
    return n


# ───────────────────────────────────────────────────────────── 4. avisos
def en_silencio(ahora: datetime) -> bool:
    """¿Es hora de silencio en Chile? `ahora` es UTC naive. Solo lo crítico se avisa dentro del silencio."""
    h = ahora.replace(tzinfo=ZoneInfo("UTC")).astimezone(TZ_CHILE).hour
    ini, fin = settings.OPS_SILENCIO_INICIO, settings.OPS_SILENCIO_FIN
    return (h >= ini or h < fin) if ini > fin else (ini <= h < fin)


def _linea(e: OpsEvento, ahora: datetime) -> str:
    desde = a_utc(e.primera_vez)
    cuando = f" · desde {desde.replace(tzinfo=ZoneInfo('UTC')).astimezone(TZ_CHILE):%H:%M}" if desde else ""
    texto = f"{ICONO[e.nivel]} <b>{html.escape(e.titulo)}</b>{cuando}"
    if e.detalle:
        texto += f"\n{html.escape(e.detalle)}"
    if e.accion:
        texto += f"\n↳ {html.escape(e.accion)}"
    return texto


async def avisar(db: Session, resueltos: list[OpsEvento], enviar: Enviar, ahora: datetime | None = None) -> int:
    """Manda lo que corresponde: críticos al instante, avisos agrupados y de día, recuperaciones. Devuelve cuántos mensajes salieron."""
    ahora = _ahora(ahora)
    ahora_txt, silencio, enviados = a_texto_utc(ahora), en_silencio(ahora), 0
    abiertos = db.query(OpsEvento).filter(OpsEvento.estado == "abierto").order_by(OpsEvento.primera_vez).all()

    def toca(e: OpsEvento, cada_h: int) -> bool:
        ultimo = a_utc(e.avisado_en)
        return ultimo is None or NIVEL[e.nivel] > NIVEL.get(e.nivel_avisado or "info", 0) or ahora - ultimo >= timedelta(hours=cada_h)

    for e in [x for x in abiertos if x.nivel == "critico" and toca(x, REPETIR_CRITICO_H)]:
        botones = [("Sí, hazlo", f"ops:si:{e.id}"), ("No", f"ops:no:{e.id}")] if e.pendiente else None
        texto = _linea(e, ahora) + (f"\n¿Hago esto? {DESCRIPCION.get(e.pendiente, e.pendiente)}" if e.pendiente else "")
        if await enviar(texto, botones):
            e.avisado_en, e.nivel_avisado, enviados = ahora_txt, e.nivel, enviados + 1
    if not silencio:
        avisos = [x for x in abiertos if x.nivel == "aviso" and toca(x, REPETIR_AVISO_H)]
        permisos = [x for x in avisos if x.pendiente]
        for e in permisos:     # lo que pide permiso va solo, con sus botones
            texto = _linea(e, ahora) + f"\n¿Hago esto? {DESCRIPCION.get(e.pendiente, e.pendiente)}"
            if await enviar(texto, [("Sí, hazlo", f"ops:si:{e.id}"), ("No", f"ops:no:{e.id}")]):
                e.avisado_en, e.nivel_avisado, enviados = ahora_txt, e.nivel, enviados + 1
        resto = [x for x in avisos if not x.pendiente]
        if resto and await enviar(f"🟡 {len(resto)} aviso(s) del sistema\n\n" + "\n\n".join(_linea(e, ahora) for e in resto[:8]), None):
            for e in resto:
                e.avisado_en, e.nivel_avisado = ahora_txt, e.nivel
            enviados += 1
    for e in resueltos:
        if e.avisado_en and (e.nivel == "critico" or not silencio) and await enviar(f"✅ Volvió a la normalidad: {html.escape(e.titulo)}", None):
            enviados += 1
    db.commit()
    return enviados


async def resumen_diario(db: Session, senales: dict | None, enviar: Enviar, ahora: datetime | None = None) -> bool:
    """Un mensaje corto al día (de día): que el sistema está vivo y qué pasó en 24 h. Si un día no llega, eso mismo es la alarma (OP-10)."""
    from backend.api.services import ops_senales

    ahora = _ahora(ahora)
    if senales is None or senales.get("_acceso") or en_silencio(ahora):
        return False
    hoy = ahora.replace(tzinfo=ZoneInfo("UTC")).astimezone(TZ_CHILE).strftime("%Y-%m-%d")
    previo, _ = ops_senales.leer_estado(db, "resumen_diario")
    if (previo or {}).get("fecha") == hoy:
        return False
    desde = a_texto_utc(ahora - timedelta(hours=24))
    abiertos = db.query(OpsEvento).filter(OpsEvento.estado == "abierto").count()
    resueltos = db.query(OpsEvento).filter(OpsEvento.estado == "resuelto", OpsEvento.resuelto_en >= desde).count()
    nuevos = db.query(OpsEvento).filter(OpsEvento.primera_vez >= desde).count()
    v = senales.get("verificacion") or {}
    cerradas = (v.get("por_estado") or {}).get("final", 0)
    cuotas = " · ".join(f"{n} {round(c['pct_restante'] * 100)} %" for n, c in sorted((senales.get("cuotas") or {}).items()) if c.get("pct_restante") is not None)
    lineas = ["ℹ️ Resumen del día", f"Eventos: {abiertos} abierto(s), {nuevos} nuevo(s), {resueltos} resuelto(s) en 24 h",
              f"Verificación: {cerradas} cerrada(s), {v.get('atrasadas', 0)} atrasada(s)"] + ([f"Cuotas: {cuotas}"] if cuotas else [])
    texto = "\n".join(lineas)
    if not await enviar(texto, None):
        return False
    ops_senales.guardar_estado(db, "resumen_diario", {"fecha": hoy}, ahora)
    return True


# ───────────────────────────────────────────────────────────── ciclo completo y entradas reales
async def ciclo(db: Session, *, pedir_senales: PedirSenales, ejecutar_accion: EjecutarAccion, enviar: Enviar, ahora: datetime | None = None, con_resumen: bool = True) -> dict:
    """Un ciclo del coordinador. Nunca lanza: si algo falla se registra y el siguiente ciclo sigue."""
    ahora = _ahora(ahora)
    try:
        senales = await pedir_senales()
    except Exception:  # noqa: BLE001
        log.warning("el coordinador no pudo leer las señales", exc_info=True)
        senales = None
    hallazgos = evaluar(senales)
    resueltos = aplicar(db, hallazgos, ahora)
    vencer_permisos(db, ahora)
    acciones = await ejecutar_acciones(db, hallazgos, ejecutar_accion, ahora) if senales is not None and not senales.get("_acceso") else []
    enviados = await avisar(db, resueltos, enviar, ahora)
    resumen = await resumen_diario(db, senales, enviar, ahora) if con_resumen else False
    return {"hallazgos": len(hallazgos), "resueltos": len(resueltos), "acciones": acciones, "mensajes": enviados + int(resumen), "resumen_diario": resumen}


PREGUNTA_ESTADO = re.compile(r"\b(como va el sistema|como andan? (el |los )?(sistema|bot|modelo|backend)|estado del sistema|hay (algun )?(problema|falla|error)s?( en el sistema)?|como esta (el )?(sistema|bot|backend|modelo)|todo bien con el sistema)\b")


def consulta_estado(db: Session, es_admin: bool, mensaje_normalizado: str) -> str | None:
    """«¿Cómo va el sistema?» para el administrador: responde con lo que el coordinador midió, en texto plano. Para cualquier otra persona, None (el agente sigue su camino)."""
    if not es_admin or not PREGUNTA_ESTADO.search(mensaje_normalizado or ""):
        return None
    return html.unescape(re.sub(r"</?b>", "", resumen_texto(db)))


def resumen_texto(db: Session) -> str:
    """Lo que responde `/sistema` y «¿cómo va el sistema?»: solo lo que el coordinador midió (la IA no inventa nada)."""
    abiertos = db.query(OpsEvento).filter(OpsEvento.estado == "abierto").order_by(OpsEvento.nivel, OpsEvento.primera_vez).all()
    if not abiertos:
        return "✅ Todo en orden: no hay eventos abiertos."
    criticos = [e for e in abiertos if e.nivel == "critico"]
    cab = f"{ICONO['critico'] if criticos else ICONO['aviso']} {len(abiertos)} evento(s) abierto(s), {len(criticos)} crítico(s)"
    return cab + "\n\n" + "\n\n".join(_linea(e, utc_ahora().replace(tzinfo=None)) for e in sorted(abiertos, key=lambda x: -NIVEL[x.nivel])[:10])


def _cabecera_admin() -> str | None:
    from backend.api.services.agent_guard import autorizacion_sports

    return autorizacion_sports("coordinador", None, admin=True)


def crear_entradas_reales(client: httpx.AsyncClient) -> tuple[PedirSenales, EjecutarAccion, Enviar]:
    """Las tres entradas del ciclo conectadas al backend real y a Telegram (por el bot del agente)."""
    base = settings.SPORTS_BACKEND_URL.rstrip("/")

    async def pedir() -> dict | None:
        cab = _cabecera_admin()
        r = None
        for intento in range(SONDEOS_ANTES_DE_DAR_POR_CAIDO):
            try:
                r = await client.get(f"{base}/api/v1/ops/senales", headers={"Authorization": cab} if cab else None, timeout=8)
                break
            except Exception:  # noqa: BLE001 — sin red o caído: eso es la señal, pero un solo sondeo fallido no basta
                log.debug("pedir: sondeo %s fallido (el flujo sigue)", intento + 1, exc_info=True)
                if intento + 1 < SONDEOS_ANTES_DE_DAR_POR_CAIDO:
                    await asyncio.sleep(PAUSA_ENTRE_SONDEOS_S)
        if r is None:
            return None
        if r.status_code in (401, 403):
            return {"_acceso": r.status_code}
        return r.json() if r.status_code == 200 else None

    async def ejecutar(accion: str) -> dict:
        cab = _cabecera_admin()
        r = await client.post(f"{base}{RUTAS[accion]}", headers={"Authorization": cab} if cab else None, timeout=120)
        r.raise_for_status()
        return r.json() if r.content else {"ok": True}

    async def enviar(texto: str, botones: list[tuple[str, str]] | None) -> bool:
        from backend.api.services.telegram_client import enviar_mensaje

        if not settings.SPORTS_ADMIN_ID:
            return False
        marcado = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in botones]]} if botones else None
        return await enviar_mensaje(client, settings.SPORTS_ADMIN_ID, texto, reply_markup=marcado, token=settings.AGENT_TELEGRAM_BOT_TOKEN or settings.TELEGRAM_BOT_TOKEN or None)

    return pedir, ejecutar, enviar


async def latido_externo(client: httpx.AsyncClient, url: str | None = None) -> bool:
    """OP-12: avisa a un servicio externo («estoy vivo») para que SEPA cuando toda la PC se apaga, cosa que el coordinador no puede contar solo.
    Un GET a la URL configurada en `OPS_LATIDO_EXTERNO_URL` (healthchecks.io, UptimeRobot, Better Stack…: todos aceptan un GET). Sin URL no hace nada.
    La URL es secreta (identifica el monitor): nunca se registra. Un fallo devuelve False y no rompe el ciclo."""
    destino = (url if url is not None else settings.OPS_LATIDO_EXTERNO_URL).strip()
    if not destino:
        return False
    try:
        r = await client.get(destino, timeout=10)
    except Exception as exc:  # noqa: BLE001 — sin red: el servicio externo avisará por su cuenta
        log.warning("latido externo sin respuesta (%s)", type(exc).__name__)
        return False
    if r.status_code >= 400:
        log.warning("latido externo rechazado (HTTP %s)", r.status_code)
    return r.status_code < 400


async def bucle() -> None:
    """Corre para siempre en el proceso del agente. Un fallo del ciclo se registra y no mata al bucle."""
    from backend.api.db.session import SessionLocal

    async with httpx.AsyncClient() as client:
        pedir, ejecutar, enviar = crear_entradas_reales(client)
        while True:
            try:
                with SessionLocal() as db:
                    await ciclo(db, pedir_senales=pedir, ejecutar_accion=ejecutar, enviar=enviar)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("ciclo del coordinador falló; se reintenta en el siguiente")
            await latido_externo(client)
            await asyncio.sleep(max(10, settings.OPS_INTERVALO_S))
