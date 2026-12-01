"""bot/laplace_agent_bot_ops.py — `/sistema` y los botones Sí/No del coordinador operativo (solo administradores, plan agente/06 OP-7 y OP-8)."""
from __future__ import annotations

import logging

import re

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from backend.api.bot.laplace_agent_bot_acceso import _es_admin, protegido, solo_admin
from backend.api.core.config import settings
from backend.api.db.session import SessionLocal
from backend.api.services import ops_coordinador
from backend.api.services.agent_guard import autorizacion_sports

log = logging.getLogger("laplace.agent_telegram")


@protegido
@solo_admin
async def cmd_sistema(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Estado de lo que el coordinador vigila: solo eventos medidos, sin IA de por medio."""
    with SessionLocal() as db:
        texto = ops_coordinador.resumen_texto(db)
    await update.effective_message.reply_text(texto, parse_mode="HTML")


async def decidir_boton(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Pulsó «Sí, hazlo» o «No» en un aviso del coordinador. Solo los administradores pueden; un doble clic no ejecuta dos veces."""
    consulta = update.callback_query
    if consulta is None or not consulta.data:
        return
    if not _es_admin(update):
        await consulta.answer("Solo el administrador puede decidir esto.", show_alert=True)
        return
    _, decision, evento = consulta.data.split(":")
    async with httpx.AsyncClient() as client:
        _, ejecutar, _ = ops_coordinador.crear_entradas_reales(client)
        with SessionLocal() as db:
            respuesta = await ops_coordinador.decidir(db, int(evento), decision, ejecutar)
    await consulta.answer(respuesta[:180])
    try:
        await consulta.edit_message_reply_markup(reply_markup=None)   # quita los botones: ya se decidió
    except Exception:  # noqa: BLE001
        log.debug("no se pudieron quitar los botones", exc_info=True)


# ───────────────────────────── modo automático e informe del día (AUT-26)
async def _backend(update: Update, metodo: str, ruta: str, cuerpo: dict | None = None) -> dict:
    """Una llamada al backend como administrador (el mismo permiso que usa el coordinador). Falla con la excepción de `httpx` si no responde."""
    cabecera = autorizacion_sports(f"telegram:{update.effective_user.id}", None, admin=True)
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.request(metodo, f"{settings.SPORTS_BACKEND_URL.rstrip('/')}{ruta}", json=cuerpo, headers={"Authorization": cabecera} if cabecera else None)
        r.raise_for_status()
        return r.json()


def _texto_automatico(d: dict, puesta_al_dia: list[str] | None = None) -> str:
    g = d.get("guardado") or {}
    partes = [f"Modo automático: {'ACTIVO' if d.get('activo') else 'EN PAUSA'}."]
    if not d.get("activo"):
        partes.append(f"Pausado por {d.get('cambiado_por') or 'un administrador'}: no se pronostica ni se verifica hasta reactivarlo.")
    partes.append(f"Últimas 24 h: {g.get('pronosticos_24h', 0)} pronósticos, {g.get('verificados_24h', 0)} verificados, {g.get('en_cola', 0)} en cola.")
    ciclo = d.get("ciclo") or {}
    if ciclo:
        partes.append(f"Último ciclo del agente: {ciclo.get('estado', '?')}.")
    if puesta_al_dia:
        partes.append(f"Puesta al día en marcha: {len(puesta_al_dia)} tareas (recuperar lo de hoy y un ciclo del agente).")
    return "\n".join(partes)


def _teclado_automatico(activo: bool) -> InlineKeyboardMarkup:
    boton = InlineKeyboardButton("Pausar", callback_data="auto:pedir:pausa") if activo else InlineKeyboardButton("Activar", callback_data="auto:aplicar:activar")
    return InlineKeyboardMarkup([[boton]])


@protegido
@solo_admin
async def cmd_automatico(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Estado del modo automático con el botón para pausarlo o activarlo (igual que la pantalla «Automático» de la web)."""
    try:
        d = await _backend(update, "GET", "/api/v1/ops/automatico")
    except Exception:  # noqa: BLE001 — sin backend no hay estado que mostrar
        log.debug("cmd_automatico: backend sin respuesta", exc_info=True)
        await update.effective_message.reply_text("No pude leer el modo automático: ¿está encendido el backend?")
        return
    await update.effective_message.reply_text(_texto_automatico(d), reply_markup=_teclado_automatico(bool(d.get("activo"))))


async def decidir_automatico(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Botones del modo automático: pausar pide confirmación; activar y confirmar llaman al backend. Solo administradores."""
    consulta = update.callback_query
    if consulta is None or not consulta.data:
        return
    if not _es_admin(update):
        await consulta.answer("Solo el administrador puede hacer esto.", show_alert=True)
        return
    try:
        _, paso, accion = consulta.data.split(":")
    except ValueError:
        return
    if paso == "pedir":
        confirmar = InlineKeyboardMarkup([[InlineKeyboardButton("Sí, pausar", callback_data="auto:aplicar:pausa"), InlineKeyboardButton("Cancelar", callback_data="auto:cancelar:x")]])
        await consulta.answer()
        await consulta.edit_message_text("¿Pausar? Se detienen los trabajos programados; no se borra nada y la vigilancia sigue.", reply_markup=confirmar)
        return
    if paso == "cancelar":
        await consulta.answer("Sin cambios")
        try:
            await consulta.edit_message_reply_markup(reply_markup=None)
        except Exception:  # noqa: BLE001
            log.debug("no se pudieron quitar los botones", exc_info=True)
        return
    activo = accion == "activar"
    try:
        d = await _backend(update, "POST", "/api/v1/ops/automatico", {"activo": activo, "motivo": "desde Telegram"})
    except Exception:  # noqa: BLE001
        log.warning("decidir_automatico: no se pudo cambiar el modo", exc_info=True)
        await consulta.answer("No se pudo cambiar el modo automático. Revisa que el backend esté encendido.", show_alert=True)
        return
    await consulta.answer("Modo automático activo" if d.get("activo") else "Modo automático en pausa")
    await consulta.edit_message_text(_texto_automatico(d, d.get("puesta_al_dia")), reply_markup=_teclado_automatico(bool(d.get("activo"))))


@protegido
@solo_admin
async def cmd_informe(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """El informe comparativo del día (hoy, o la fecha que se pida: `/informe 2026-11-25`): lo mismo que se manda a las 21:30."""
    fecha = (context.args[0] if getattr(context, "args", None) else "").strip()
    if fecha and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
        await update.effective_message.reply_text("La fecha debe ser AAAA-MM-DD, por ejemplo /informe 2026-11-25.")
        return
    try:
        d = await _backend(update, "GET", "/api/v1/ops/informe-diario" + (f"?fecha={fecha}" if fecha else ""))
    except Exception:  # noqa: BLE001
        log.debug("cmd_informe: backend sin respuesta", exc_info=True)
        await update.effective_message.reply_text("No pude leer el informe: ¿está encendido el backend?")
        return
    await update.effective_message.reply_text(str(d.get("texto") or "Sin informe para ese día.")[:3800])
