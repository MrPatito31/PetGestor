"""Blueprint de rutas e integración para Telegram Bot."""

import logging
from flask import Blueprint, Response, abort, flash, jsonify, redirect, request, url_for
from flask_login import login_required

from app import db
from app.models.cita import Cita
import app.services.telegram_service as telegram_service

logger = logging.getLogger(__name__)

telegram_bp = Blueprint("telegram", __name__)


# ── Código QR de Vinculación ──────────────────────────────────────────────────

@telegram_bp.route("/qr/<int:cita_id>")
def qr(cita_id: int):
    """Retorna el código QR vectorizado (SVG) para vincular la cita en Telegram."""
    cita = db.get_or_404(Cita, cita_id)
    link = telegram_service.generar_link_bot_telegram(cita)
    if not link:
        abort(404, description="Bot de Telegram no configurado.")

    svg_data = telegram_service.generar_qr_svg(link)
    return Response(
        svg_data,
        mimetype="image/svg+xml",
        headers={"Cache-Control": "public, max-age=300"},
    )


# ── Webhook de Telegram (Opcional en Producción) ───────────────────────────────

@telegram_bp.route("/webhook", methods=["POST"])
def webhook():
    """
    Recibe updates de Telegram cuando se tiene configurado un Webhook.
    Procesa /start cita_<id> y vincula el chat de forma inmediata.
    """
    update = request.get_json(silent=True)
    if not update:
        return jsonify({"ok": True})

    try:
        ok, motivo = telegram_service.procesar_update_dict(update)
        logger.debug(f"Webhook Telegram procesado: {motivo} (ok={ok})")
    except Exception as e:
        logger.error(f"Error procesando webhook de Telegram: {e}")

    # Siempre responder 200 a Telegram para evitar reintentos continuos
    return jsonify({"ok": True})


# ── API de Estado y Sincronización Automática ──────────────────────────────────

@telegram_bp.route("/estado/<int:cita_id>")
def estado(cita_id: int):
    """
    API JSON consultada por la vista de confirmación y el detalle de cita admin.
    Si la cita aún no está vinculada, sincroniza los updates pendientes vía getUpdates.
    """
    cita = db.get_or_404(Cita, cita_id)

    # Si aún no está vinculada, intentamos consultar updates pendientes
    if not cita.telegram_chat_id:
        telegram_service.sincronizar_updates()

    chat_id = telegram_service._resolver_chat_id(cita)

    return jsonify({
        "cita_id": cita.id,
        "canal": cita.canal_notificacion,
        "telegram_vinculado": bool(chat_id),
        "chat_id": chat_id,
        "telegram_enviado": cita.telegram_enviado,
        "whatsapp_enviado": cita.whatsapp_enviado,
    })


@telegram_bp.route("/sincronizar", methods=["POST"])
@login_required
def sincronizar():
    """Permite al administrador sincronizar updates de Telegram con un clic."""
    res = telegram_service.sincronizar_updates()
    if res.get("exito"):
        procesados = res.get("procesados", 0)
        flash(f"Sincronización con Telegram exitosa. {procesados} mensaje(s) procesado(s).", "info")
    else:
        flash(f"No se pudo sincronizar con Telegram: {res.get('error')}", "warning")

    destino = request.referrer if (request.referrer and request.referrer.startswith(request.host_url)) else url_for("admin_citas.index")
    return redirect(destino)


# ── Vinculación Manual por Administrador ───────────────────────────────────────

@telegram_bp.route("/vincular-manual/<int:cita_id>", methods=["POST"])
@login_required
def vincular_manual(cita_id: int):
    """Permite al admin ingresar o corregir manualmente el Chat ID de Telegram."""
    chat_id = request.form.get("chat_id", "").strip()
    if not chat_id:
        flash("Debes ingresar un Chat ID válido.", "warning")
        return redirect(url_for("admin_citas.detalle", cita_id=cita_id))

    exito = telegram_service.vincular_chat_id(cita_id, chat_id, responder=True)
    if exito:
        flash(f"Telegram Chat ID '{chat_id}' vinculado exitosamente a la cita #{cita_id}.", "success")
    else:
        flash(f"No se encontró la cita #{cita_id}.", "danger")

    return redirect(url_for("admin_citas.detalle", cita_id=cita_id))


# ── Redirección de compatibilidad ─────────────────────────────────────────────

@telegram_bp.route("/vincular/<int:cita_id>", defaults={"token": ""})
@telegram_bp.route("/vincular/<int:cita_id>/<path:token>")
def vincular(cita_id: int, token: str = ""):
    """Redirige al cliente a la página de confirmación de su cita."""
    return redirect(url_for("cliente.confirmacion_telegram", cita_id=cita_id))
