"""Servicio de notificaciones e integración con Telegram Bot API.

Diseñado para ser simple, robusto y fácil de mantener:
- Funciona con getUpdates (long polling / sync bajo demanda) o con Webhook opcional.
- No requiere configurar dominios públicos ni túneles SSL para pruebas locales.
- Utiliza formato HTML seguro para prevenir caídas por caracteres especiales.
- Asocia el chat_id a la cita y al perfil del cliente para no tener que revincular.
"""

import html
import io
import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional, Union

import qrcode
import qrcode.image.svg
import requests
from flask import current_app

from app import db
from app.models.cita import Cita

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"


# ── Configuración y Helpers ───────────────────────────────────────────────────

def _token() -> str:
    """Retorna el token del bot desde la configuración de Flask."""
    return (current_app.config.get("TELEGRAM_BOT_TOKEN") or "").strip()


def _bot_username() -> str:
    """Retorna el @username del bot sin '@'."""
    username = (current_app.config.get("TELEGRAM_BOT_USERNAME") or "").strip()
    return username.lstrip("@")


def telegram_configurado() -> bool:
    """Indica si el bot tiene token configurado."""
    return bool(_token())


def _esc(texto: Any) -> str:
    """Escapa caracteres HTML para envío seguro a Telegram."""
    return html.escape(str(texto or ""))


def _enviar_mensaje_telegram(chat_id: Union[str, int], texto_html: str) -> dict[str, Any]:
    """
    Envía un mensaje formateado en HTML vía Telegram Bot API.
    Si falla el parseo HTML, reintenta enviándolo como texto plano.
    """
    token = _token()
    if not token:
        return {
            "exito": False,
            "error": "Telegram no configurado (falta TELEGRAM_BOT_TOKEN en .env).",
        }

    url = TELEGRAM_API.format(token=token, method="sendMessage")
    payload = {
        "chat_id": chat_id,
        "text": texto_html,
        "parse_mode": "HTML",
    }

    try:
        resp = requests.post(url, json=payload, timeout=12)
        data = resp.json()

        if resp.status_code == 200 and data.get("ok"):
            return {"exito": True, "message_id": data["result"]["message_id"]}

        # Si el error es de parseo HTML, reintentar en texto plano sin formato
        desc = data.get("description", "")
        if "can't parse entities" in desc.lower() or "parse" in desc.lower():
            logger.warning(f"Fallo de parseo HTML en Telegram ({desc}), reintentando texto plano...")
            payload.pop("parse_mode", None)
            resp2 = requests.post(url, json=payload, timeout=12)
            data2 = resp2.json()
            if resp2.status_code == 200 and data2.get("ok"):
                return {"exito": True, "message_id": data2["result"]["message_id"]}

        return {
            "exito": False,
            "error": data.get("description", f"Error Telegram HTTP {resp.status_code}"),
        }

    except requests.exceptions.Timeout:
        return {"exito": False, "error": "Tiempo de espera agotado al conectar con Telegram."}
    except requests.exceptions.RequestException as e:
        return {"exito": False, "error": f"Error de conexión con Telegram: {e}"}
    except Exception as e:
        return {"exito": False, "error": f"Error inesperado al enviar Telegram: {e}"}


# ── Formato de Textos ────────────────────────────────────────────────────────

_DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _formatear_fecha(dt: datetime) -> str:
    """Formatea la fecha de forma amigable: 'Lunes 16/11/2026'."""
    dia = _DIAS_SEMANA[dt.weekday()]
    return f"{dia} {dt.strftime('%d/%m/%Y')}"


def _formatear_precio(monto: Union[float, int, Decimal, str]) -> str:
    """Formatea monto en pesos chilenos: $18.000."""
    try:
        return f"${int(monto):,}".replace(",", ".")
    except (ValueError, TypeError):
        return f"${monto}"


def _info_negocio() -> tuple[str, str, str]:
    """Obtiene datos del negocio desde la configuración."""
    negocio = current_app.config.get("NEGOCIO_NOMBRE", "PetGestor").strip()
    telefono = current_app.config.get("NEGOCIO_TELEFONO", "").strip()
    direccion = current_app.config.get("NEGOCIO_DIRECCION", "").strip()
    return negocio, telefono, direccion


# ── Constructores de Mensajes (HTML) ─────────────────────────────────────────

def _construir_mensaje_confirmacion(cita: Cita) -> str:
    negocio, telefono, direccion = _info_negocio()
    fecha_str = _formatear_fecha(cita.fecha_hora_inicio)
    hora_ini = cita.fecha_hora_inicio.strftime("%H:%M")
    hora_fin = cita.fecha_hora_fin.strftime("%H:%M")

    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"

    linea_dir = f"\n📍 <b>Dirección:</b> {_esc(direccion)}" if direccion else ""
    linea_tel = f"\n📞 Consultas o cambios al <b>{_esc(telefono)}</b>." if telefono else ""

    return (
        f"🐾 <b>{_esc(negocio)}</b> — Cita Confirmada\n\n"
        f"Hola <b>{_esc(cliente_nombre)}</b>, confirmamos tu cita:\n"
        f"• <b>Mascota:</b> {_esc(mascota_nombre)}\n"
        f"• <b>Servicio:</b> {_esc(servicio_nombre)}\n"
        f"• <b>Fecha:</b> {fecha_str} ({hora_ini} a {hora_fin} hrs)\n"
        f"• <b>Total:</b> {_formatear_precio(cita.precio_final)}"
        f"{linea_dir}\n\n"
        f"¡Te esperamos!{linea_tel}"
    )


def _construir_mensaje_recordatorio(cita: Cita) -> str:
    negocio, telefono, direccion = _info_negocio()
    hora_ini = cita.fecha_hora_inicio.strftime("%H:%M")
    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"

    linea_dir = f"\n📍 <b>Dirección:</b> {_esc(direccion)}" if direccion else ""
    linea_tel = f" Dudas al <b>{_esc(telefono)}</b>." if telefono else ""

    return (
        f"⏰ <b>{_esc(negocio)}</b> — Recordatorio de Cita\n\n"
        f"Hola <b>{_esc(cliente_nombre)}</b>, te recordamos tu cita de mañana:\n"
        f"• <b>Mascota:</b> {_esc(mascota_nombre)} ({_esc(servicio_nombre)})\n"
        f"• <b>Horario:</b> {hora_ini} hrs"
        f"{linea_dir}\n\n"
        f"Por favor llegar 5 min antes.{linea_tel}"
    )


def _construir_mensaje_en_proceso(cita: Cita) -> str:
    negocio, _, _ = _info_negocio()
    hora_fin = cita.fecha_hora_fin.strftime("%H:%M")
    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"

    return (
        f"✂️ <b>{_esc(negocio)}</b> — En Proceso\n\n"
        f"Hola <b>{_esc(cliente_nombre)}</b>, <b>{_esc(mascota_nombre)}</b> ya está en su atención ({_esc(servicio_nombre)}).\n"
        f"• <b>Término estimado:</b> {hora_fin} hrs\n\n"
        f"Te avisaremos apenas esté listo(a) para su retiro."
    )


def _construir_mensaje_finalizada(cita: Cita) -> str:
    negocio, telefono, direccion = _info_negocio()
    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"

    linea_dir = f"\n📍 <b>Retiro en:</b> {_esc(direccion)}" if direccion else ""
    linea_tel = f" Contacto: <b>{_esc(telefono)}</b>." if telefono else ""

    return (
        f"✨ <b>{_esc(negocio)}</b> — ¡Listo para retiro!\n\n"
        f"Hola <b>{_esc(cliente_nombre)}</b>, <b>{_esc(mascota_nombre)}</b> ya terminó su sesión de {_esc(servicio_nombre)}.\n"
        f"• <b>Total:</b> {_formatear_precio(cita.precio_final)}"
        f"{linea_dir}\n\n"
        f"¡Ya puedes pasar a buscarlo(a)!{linea_tel}"
    )


def _construir_mensaje_reagendada(cita: Cita, fecha_anterior: str = "", hora_anterior: str = "") -> str:
    negocio, telefono, direccion = _info_negocio()
    fecha_nueva = _formatear_fecha(cita.fecha_hora_inicio)
    hora_ini = cita.fecha_hora_inicio.strftime("%H:%M")
    hora_fin = cita.fecha_hora_fin.strftime("%H:%M")
    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"

    linea_dir = f"\n📍 <b>Dirección:</b> {_esc(direccion)}" if direccion else ""
    linea_tel = f"\n📞 Dudas o cambios al <b>{_esc(telefono)}</b>." if telefono else ""

    return (
        f"🗓️ <b>{_esc(negocio)}</b> — Cita Reagendada\n\n"
        f"Hola <b>{_esc(cliente_nombre)}</b>, la cita de <b>{_esc(mascota_nombre)}</b> fue reagendada:\n"
        f"• <b>Servicio:</b> {_esc(servicio_nombre)}\n"
        f"• <b>Nueva fecha:</b> {fecha_nueva} ({hora_ini} a {hora_fin} hrs)"
        f"{linea_dir}"
        f"{linea_tel}"
    )


def _construir_mensaje_cancelada(cita: Cita) -> str:
    negocio, telefono, _ = _info_negocio()
    fecha_str = _formatear_fecha(cita.fecha_hora_inicio)
    hora_ini = cita.fecha_hora_inicio.strftime("%H:%M")
    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"
    linea_tel = f"\n\nPara reagendar o consultas, contáctanos al <b>{_esc(telefono)}</b>." if telefono else ""

    return (
        f"❌ <b>{_esc(negocio)}</b> — Cita Cancelada\n\n"
        f"Hola <b>{_esc(cliente_nombre)}</b>, la cita de <b>{_esc(mascota_nombre)}</b> para el "
        f"<b>{fecha_str} a las {hora_ini} hrs</b> ({_esc(servicio_nombre)}) ha sido cancelada."
        f"{linea_tel}"
    )


# ── Enlaces del Bot ──────────────────────────────────────────────────────────

def generar_link_bot_telegram(cita: Cita) -> str:
    """
    Genera el deep-link directo al bot para que el cliente presione «Iniciar».
    Formato estándar de Telegram: https://t.me/<BOT_USERNAME>?start=cita_<cita_id>
    """
    username = _bot_username()
    if not username:
        return ""
    return f"https://t.me/{username}?start=cita_{cita.id}"


def generar_link_vinculacion(cita: Cita) -> str:
    """
    Retorna el enlace para que el cliente vincule su Telegram.
    Apunta directamente al bot de Telegram.
    """
    return generar_link_bot_telegram(cita)


def generar_qr_svg(texto: str) -> str:
    """
    Genera un código QR en formato SVG vectorizado para incrustar o servir directamente.
    No requiere dependencias C adicionales ni librerías pesadas.
    """
    factory = qrcode.image.svg.SvgPathImage
    img = qrcode.make(texto, image_factory=factory, box_size=8, border=1)
    stream = io.BytesIO()
    img.save(stream)
    return stream.getvalue().decode("utf-8")


# ── Vinculación y Procesamiento de Mensajes ───────────────────────────────────

def vincular_chat_id(cita_id: int, chat_id: Union[str, int], responder: bool = True) -> bool:
    """
    Asocia el chat_id a la cita y a su cliente.
    Opcionalmente envía mensaje de bienvenida en Telegram confirmando el enlace.
    """
    cita = db.session.get(Cita, cita_id)
    if not cita:
        return False

    chat_id_str = str(chat_id)
    cita.telegram_chat_id = chat_id_str

    if cita.cliente:
        cita.cliente.telegram_chat_id = chat_id_str

    db.session.commit()
    logger.info(f"Telegram chat_id={chat_id_str} vinculado con éxito a cita #{cita_id} y cliente #{cita.cliente_id}.")

    if responder:
        negocio, _, _ = _info_negocio()
        cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
        mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
        servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"
        texto = (
            f"🐾 <b>¡Hola {_esc(cliente_nombre)}!</b>\n\n"
            f"Tu Telegram ha quedado vinculado a tu cita <b>#{cita.id}</b> "
            f"({_esc(servicio_nombre)}) para <b>{_esc(mascota_nombre)}</b> en <b>{_esc(negocio)}</b>.\n\n"
            f"Aquí recibirás las confirmaciones y avisos de estado de tu atención."
        )
        _enviar_mensaje_telegram(chat_id_str, texto)

    return True


def procesar_update_dict(update: dict) -> tuple[bool, str]:
    """
    Procesa un objeto Update de Telegram (recibido por webhook o getUpdates).
    Detecta comandos /start con payload de cita y vincula el chat.
    """
    message = update.get("message") or update.get("edited_message")
    if not message:
        return False, "Sin mensaje de texto"

    chat_id = message.get("chat", {}).get("id")
    texto = (message.get("text") or "").strip()
    nombre_usuario = message.get("from", {}).get("first_name", "cliente")

    if not chat_id or not texto.startswith("/start"):
        return False, "No es /start"

    partes = texto.split(maxsplit=1)
    payload = partes[1].strip() if len(partes) > 1 else ""

    # Formatos soportados: cita_123, cita123, 123
    cita_id = None
    if payload.startswith("cita_"):
        raw = payload[5:].split("_")[0]
        if raw.isdigit():
            cita_id = int(raw)
    elif payload.startswith("cita") and payload[4:].isdigit():
        cita_id = int(payload[4:])
    elif payload.isdigit():
        cita_id = int(payload)

    if cita_id:
        exito = vincular_chat_id(cita_id, chat_id, responder=True)
        if exito:
            return True, f"Cita #{cita_id} vinculada"
        else:
            _enviar_mensaje_telegram(
                chat_id,
                f"Hola {_esc(nombre_usuario)}, no encontramos la cita #{cita_id}. "
                f"Por favor verifica con la peluquería.",
            )
            return False, f"Cita #{cita_id} no encontrada"

    # /start sin payload de cita → bienvenida genérica
    negocio, _, _ = _info_negocio()
    _enviar_mensaje_telegram(
        chat_id,
        f"🐾 <b>¡Hola {_esc(nombre_usuario)}!</b>\n\n"
        f"Bienvenido/a al bot de avisos de <b>{_esc(negocio)}</b>.\n"
        f"Para recibir avisos de tu cita, usa el botón recibido al agendar en nuestra web.",
    )
    return True, "Start genérico procesado"


def sincronizar_updates() -> dict[str, Any]:
    """
    Consulta los updates pendientes en Telegram Bot API vía getUpdates.
    Permite vincular citas sin necesidad de configurar un Webhook público.
    Reconoce los updates procesados con offset para no repetirlos.
    """
    token = _token()
    if not token:
        return {"exito": False, "error": "Bot no configurado", "procesados": 0}

    url = TELEGRAM_API.format(token=token, method="getUpdates")
    try:
        resp = requests.get(url, params={"timeout": 0, "limit": 20}, timeout=10)
        data = resp.json()
        if not data.get("ok"):
            return {"exito": False, "error": data.get("description", "Error getUpdates"), "procesados": 0}

        updates = data.get("result", [])
        if not updates:
            return {"exito": True, "procesados": 0}

        procesados = 0
        max_id = 0
        for upd in updates:
            upd_id = upd.get("update_id", 0)
            if upd_id > max_id:
                max_id = upd_id
            ok, motivo = procesar_update_dict(upd)
            if ok:
                procesados += 1

        # Confirmar recepción de updates con offset
        if max_id > 0:
            requests.get(url, params={"offset": max_id + 1, "limit": 1}, timeout=5)

        logger.info(f"Sincronización Telegram completada: {procesados} updates procesados de {len(updates)}.")
        return {"exito": True, "procesados": procesados}

    except requests.exceptions.RequestException as e:
        logger.warning(f"No se pudo sincronizar updates de Telegram: {e}")
        return {"exito": False, "error": str(e), "procesados": 0}


# ── Funciones Públicas de Notificación ────────────────────────────────────────

def _resolver_chat_id(cita: Cita) -> Optional[str]:
    """Obtiene el chat_id de la cita o de su cliente, guardándolo en la cita si faltaba."""
    chat_id = cita.telegram_chat_id
    if not chat_id and cita.cliente and cita.cliente.telegram_chat_id:
        chat_id = cita.cliente.telegram_chat_id
        cita.telegram_chat_id = chat_id
        db.session.commit()
    return chat_id


def enviar_confirmacion_cita(cita: Cita, forzar: bool = False) -> dict[str, Any]:
    """Envía la confirmación inicial de cita por Telegram."""
    if cita.telegram_enviado and not forzar:
        return {"exito": False, "error": "Notificación ya fue enviada previamente."}

    chat_id = _resolver_chat_id(cita)
    if not chat_id:
        return {
            "exito": False,
            "error": "El cliente aún no ha iniciado el bot de Telegram para esta cita.",
        }

    mensaje = _construir_mensaje_confirmacion(cita)
    res = _enviar_mensaje_telegram(chat_id, mensaje)

    if res["exito"]:
        cita.telegram_enviado = True
        db.session.commit()
        logger.info(f"Telegram confirmación enviada para cita #{cita.id}.")
    else:
        logger.error(f"Error al enviar Telegram para cita #{cita.id}: {res.get('error')}")

    return res


def enviar_recordatorio_cita(cita: Cita) -> dict[str, Any]:
    """Envía recordatorio previo a la cita (llamar desde scheduler)."""
    chat_id = _resolver_chat_id(cita)
    if not chat_id:
        return {"exito": False, "error": "Sin Telegram vinculado."}

    mensaje = _construir_mensaje_recordatorio(cita)
    return _enviar_mensaje_telegram(chat_id, mensaje)


def enviar_notificacion_en_proceso(cita: Cita) -> dict[str, Any]:
    """Avisa al cliente que su mascota está siendo atendida."""
    chat_id = _resolver_chat_id(cita)
    if not chat_id:
        return {"exito": False, "error": "Sin Telegram vinculado."}

    mensaje = _construir_mensaje_en_proceso(cita)
    return _enviar_mensaje_telegram(chat_id, mensaje)


def enviar_notificacion_finalizada(cita: Cita) -> dict[str, Any]:
    """Avisa al cliente que el servicio terminó y puede retirar su mascota."""
    chat_id = _resolver_chat_id(cita)
    if not chat_id:
        return {"exito": False, "error": "Sin Telegram vinculado."}

    mensaje = _construir_mensaje_finalizada(cita)
    return _enviar_mensaje_telegram(chat_id, mensaje)


def enviar_notificacion_reagendada(cita: Cita, fecha_anterior: str = "", hora_anterior: str = "") -> dict[str, Any]:
    """Avisa al cliente que su cita fue reagendada."""
    chat_id = _resolver_chat_id(cita)
    if not chat_id:
        return {"exito": False, "error": "Sin Telegram vinculado."}

    mensaje = _construir_mensaje_reagendada(cita, fecha_anterior, hora_anterior)
    return _enviar_mensaje_telegram(chat_id, mensaje)


def enviar_notificacion_cancelada(cita: Cita) -> dict[str, Any]:
    """Avisa al cliente que su cita ha sido cancelada."""
    chat_id = _resolver_chat_id(cita)
    if not chat_id:
        return {"exito": False, "error": "Sin Telegram vinculado."}

    mensaje = _construir_mensaje_cancelada(cita)
    return _enviar_mensaje_telegram(chat_id, mensaje)
