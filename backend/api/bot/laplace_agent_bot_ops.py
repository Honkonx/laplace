"""bot/laplace_agent_bot_ops.py — `/sistema` y los botones Sí/No del coordinador operativo (solo administradores, plan agente/06 OP-7 y OP-8)."""
from __future__ import annotations

import logging

import httpx
from telegram import Update
from telegram.ext import ContextTypes

from backend.api.bot.laplace_agent_bot_acceso import _es_admin, protegido, solo_admin
from backend.api.db.session import SessionLocal
from backend.api.services import ops_coordinador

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
