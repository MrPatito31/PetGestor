"""Envío de mensajes y notificaciones vía WhatsApp con UltraMsg y enlaces directos."""

import logging
import urllib.parse
from datetime import datetime
from decimal import Decimal
from typing import Any, Union

import requests
from flask import current_app

from app import db
from app.models.cita import Cita

logger = logging.getLogger(__name__)


# ── Helpers de número ─────────────────────────────────────────────────────────

def _formatear_numero_ultramsg(telefono: str) -> str:
    """Convierte un número chileno al formato internacional sin el prefijo whatsapp:."""
    tel = telefono.replace(" ", "").replace("-", "")

    if tel.startswith("whatsapp:"):
        tel = tel.replace("whatsapp:", "")

    if tel.startswith("+"):
        return tel

    if tel.startswith("0"):
        tel = tel[1:]

    return f"+56{tel}"


def _formatear_numero_wame(telefono: str) -> str:
    """Formatea el número para usar en enlaces wa.me (sin '+' ni espacios)."""
    tel = _formatear_numero_ultramsg(telefono)
    return tel.replace("+", "")


# ── Construcción de mensajes ──────────────────────────────────────────────────

_DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _formatear_fecha(dt: datetime) -> str:
    """Formatea la fecha de forma compacta y legible en español: 'Lunes 16/11/2026'."""
    dia = _DIAS_SEMANA[dt.weekday()]
    return f"{dia} {dt.strftime('%d/%m/%Y')}"


def _formatear_precio(monto: Union[float, int, Decimal, str]) -> str:
    """Formatea monto en pesos chilenos con punto de miles: $18.000."""
    try:
        return f"${int(monto):,}".replace(",", ".")
    except (ValueError, TypeError):
        return f"${monto}"


def _info_negocio() -> tuple[str, str, str]:
    """Obtiene los datos del negocio limpios desde la configuración."""
    negocio = current_app.config.get("NEGOCIO_NOMBRE", "PetGestor").strip()
    telefono = current_app.config.get("NEGOCIO_TELEFONO", "").strip()
    direccion = current_app.config.get("NEGOCIO_DIRECCION", "").strip()
    return negocio, telefono, direccion


def _construir_mensaje_confirmacion(cita: Cita) -> str:
    """Arma el texto de confirmación conciso con los datos esenciales de la cita."""
    negocio, telefono, direccion = _info_negocio()
    fecha_str = _formatear_fecha(cita.fecha_hora_inicio)
    hora_inicio = cita.fecha_hora_inicio.strftime("%H:%M")
    hora_fin = cita.fecha_hora_fin.strftime("%H:%M")

    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"

    linea_dir = f"\n• *Dirección:* {direccion}" if direccion else ""
    linea_tel = f" Dudas o cambios al {telefono}." if telefono else ""

    return (
        f"🐾 *{negocio}* — Cita Confirmada\n\n"
        f"Hola *{cliente_nombre}*, confirmamos tu cita:\n"
        f"• *Mascota:* {mascota_nombre}\n"
        f"• *Servicio:* {servicio_nombre}\n"
        f"• *Fecha:* {fecha_str} ({hora_inicio} a {hora_fin} hrs)\n"
        f"• *Total:* {_formatear_precio(cita.precio_final)}"
        f"{linea_dir}\n\n"
        f"¡Te esperamos!{linea_tel}"
    )


# ── Enlace directo WhatsApp Web ───────────────────────────────────────────────

def generar_link_whatsapp_directo(cita: Cita) -> str:
    """Genera un enlace wa.me para abrir WhatsApp Web o App con el mensaje listo."""
    if not cita.cliente or not cita.cliente.telefono:
        return ""
    tel = _formatear_numero_wame(cita.cliente.telefono)
    mensaje = _construir_mensaje_confirmacion(cita)
    return f"https://wa.me/{tel}?text={urllib.parse.quote(mensaje)}"


# ── Backend UltraMsg ──────────────────────────────────────────────────────────

def _enviar_ultramsg(numero_destino: str, mensaje: str) -> dict[str, Any]:
    """Envía un mensaje a través de la API REST de UltraMsg."""
    instance = current_app.config.get("ULTRAMSG_INSTANCE", "")
    token = current_app.config.get("ULTRAMSG_TOKEN", "")

    if not instance or not token:
        return {"exito": False, "error": "UltraMsg no configurado (falta ULTRAMSG_INSTANCE o ULTRAMSG_TOKEN en .env)."}

    url = f"https://api.ultramsg.com/{instance}/messages/chat"
    payload = {
        "token": token,
        "to": numero_destino,
        "body": mensaje,
    }

    try:
        resp = requests.post(url, data=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        # UltraMsg devuelve {"sent": "true", "id": "...", "message": "ok"}
        if str(data.get("sent", "")).lower() == "true":
            return {"exito": True, "id": data.get("id", "")}
        else:
            return {"exito": False, "error": data.get("message", "Respuesta inesperada de UltraMsg.")}

    except requests.exceptions.Timeout:
        return {"exito": False, "error": "Tiempo de espera agotado al contactar UltraMsg."}
    except requests.exceptions.RequestException as e:
        return {"exito": False, "error": f"Error de red: {e}"}
    except Exception as e:
        return {"exito": False, "error": f"Error inesperado: {e}"}


# ── Funciones públicas ────────────────────────────────────────────────────────

def enviar_confirmacion_cita(cita: Cita, forzar: bool = False) -> dict[str, Any]:
    """Envía confirmación de WhatsApp al cliente vía UltraMsg. Evita reenvíos salvo forzar=True."""
    if cita.whatsapp_enviado and not forzar:
        logger.info(f"WhatsApp ya enviado para cita #{cita.id}, omitiendo.")
        return {"exito": False, "error": "Mensaje ya enviado anteriormente."}

    if not cita.cliente or not cita.cliente.telefono:
        return {"exito": False, "error": "El cliente no tiene teléfono registrado."}

    numero = _formatear_numero_ultramsg(cita.cliente.telefono)
    mensaje = _construir_mensaje_confirmacion(cita)

    resultado = _enviar_ultramsg(numero, mensaje)

    if resultado["exito"]:
        cita.whatsapp_enviado = True
        db.session.commit()
        logger.info(f"WhatsApp enviado para cita #{cita.id}. ID UltraMsg: {resultado.get('id')}")
    else:
        logger.error(f"Error UltraMsg cita #{cita.id}: {resultado.get('error')}")

    return resultado


def enviar_recordatorio_cita(cita: Cita) -> dict[str, Any]:
    """Envía recordatorio 24h antes de la cita (llamar desde scheduler)."""
    if not cita.cliente or not cita.cliente.telefono:
        return {"exito": False, "error": "El cliente no tiene teléfono registrado."}

    negocio, telefono, direccion = _info_negocio()
    hora_inicio = cita.fecha_hora_inicio.strftime("%H:%M")
    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"

    linea_dir = f"\n• *Dirección:* {direccion}" if direccion else ""
    linea_tel = f" Dudas al {telefono}." if telefono else ""

    mensaje = (
        f"⏰ *{negocio}* — Recordatorio de Cita\n\n"
        f"Hola *{cliente_nombre}*, te recordamos tu cita de mañana:\n"
        f"• *Mascota:* {mascota_nombre} ({servicio_nombre})\n"
        f"• *Horario:* {hora_inicio} hrs"
        f"{linea_dir}\n\n"
        f"Por favor llegar 5 min antes.{linea_tel}"
    )

    numero = _formatear_numero_ultramsg(cita.cliente.telefono)
    return _enviar_ultramsg(numero, mensaje)


def enviar_notificacion_en_proceso(cita: Cita) -> dict[str, Any]:
    """Notifica al cliente que su cita está en proceso / su mascota está siendo atendida."""
    if not cita.cliente or not cita.cliente.telefono:
        return {"exito": False, "error": "El cliente no tiene teléfono registrado."}

    negocio, _, _ = _info_negocio()
    hora_fin = cita.fecha_hora_fin.strftime("%H:%M")
    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"

    mensaje = (
        f"✂️ *{negocio}* — En Proceso\n\n"
        f"Hola *{cliente_nombre}*, *{mascota_nombre}* ya está en su atención ({servicio_nombre}).\n"
        f"• *Término estimado:* {hora_fin} hrs\n\n"
        f"Te avisaremos apenas esté listo(a) para su retiro."
    )

    numero = _formatear_numero_ultramsg(cita.cliente.telefono)
    resultado = _enviar_ultramsg(numero, mensaje)
    if resultado["exito"]:
        logger.info(f"WhatsApp 'en_proceso' enviado para cita #{cita.id}.")
    else:
        logger.error(f"Error WhatsApp 'en_proceso' cita #{cita.id}: {resultado.get('error')}")
    return resultado


def enviar_notificacion_finalizada(cita: Cita) -> dict[str, Any]:
    """Notifica al cliente que el servicio finalizó y puede retirar su mascota."""
    if not cita.cliente or not cita.cliente.telefono:
        return {"exito": False, "error": "El cliente no tiene teléfono registrado."}

    negocio, telefono, direccion = _info_negocio()
    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"

    linea_dir = f"\n• *Retiro en:* {direccion}" if direccion else ""
    linea_tel = f" Contacto: {telefono}." if telefono else ""

    mensaje = (
        f"✨ *{negocio}* — ¡Listo para retiro!\n\n"
        f"Hola *{cliente_nombre}*, *{mascota_nombre}* ya terminó su sesión de {servicio_nombre}.\n"
        f"• *Total:* {_formatear_precio(cita.precio_final)}"
        f"{linea_dir}\n\n"
        f"¡Ya puedes pasar a buscarlo(a)!{linea_tel}"
    )

    numero = _formatear_numero_ultramsg(cita.cliente.telefono)
    resultado = _enviar_ultramsg(numero, mensaje)
    if resultado["exito"]:
        logger.info(f"WhatsApp 'finalizada' enviado para cita #{cita.id}.")
    else:
        logger.error(f"Error WhatsApp 'finalizada' cita #{cita.id}: {resultado.get('error')}")
    return resultado


def enviar_notificacion_reagendada(cita: Cita, fecha_anterior: str = "", hora_anterior: str = "") -> dict[str, Any]:
    """Notifica al cliente que su cita fue reagendada a una nueva fecha/hora."""
    if not cita.cliente or not cita.cliente.telefono:
        return {"exito": False, "error": "El cliente no tiene teléfono registrado."}

    negocio, telefono, direccion = _info_negocio()
    fecha_nueva = _formatear_fecha(cita.fecha_hora_inicio)
    hora_nueva = cita.fecha_hora_inicio.strftime("%H:%M")
    hora_fin = cita.fecha_hora_fin.strftime("%H:%M")
    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"

    linea_dir = f"\n• *Dirección:* {direccion}" if direccion else ""
    linea_tel = f"\nDudas o cambios al {telefono}." if telefono else ""

    mensaje = (
        f"🗓️ *{negocio}* — Cita Reagendada\n\n"
        f"Hola *{cliente_nombre}*, la cita de *{mascota_nombre}* fue reagendada:\n"
        f"• *Servicio:* {servicio_nombre}\n"
        f"• *Nueva fecha:* {fecha_nueva} ({hora_nueva} a {hora_fin} hrs)"
        f"{linea_dir}"
        f"{linea_tel}"
    )

    numero = _formatear_numero_ultramsg(cita.cliente.telefono)
    resultado = _enviar_ultramsg(numero, mensaje)
    if resultado["exito"]:
        logger.info(f"WhatsApp 'reagendada' enviado para cita #{cita.id}.")
    else:
        logger.error(f"Error WhatsApp 'reagendada' cita #{cita.id}: {resultado.get('error')}")
    return resultado


def enviar_notificacion_cancelada(cita: Cita) -> dict[str, Any]:
    """Notifica al cliente que su cita fue cancelada."""
    if not cita.cliente or not cita.cliente.telefono:
        return {"exito": False, "error": "El cliente no tiene teléfono registrado."}

    negocio, telefono, _ = _info_negocio()
    fecha_str = _formatear_fecha(cita.fecha_hora_inicio)
    hora_inicio = cita.fecha_hora_inicio.strftime("%H:%M")
    cliente_nombre = cita.cliente.nombre if cita.cliente else "Cliente"
    mascota_nombre = cita.mascota.nombre if cita.mascota else "tu mascota"
    servicio_nombre = cita.servicio.nombre if cita.servicio else "Servicio"
    linea_tel = f"\n\nPara reagendar o consultas, contáctanos al {telefono}." if telefono else ""

    mensaje = (
        f"❌ *{negocio}* — Cita Cancelada\n\n"
        f"Hola *{cliente_nombre}*, la cita de *{mascota_nombre}* para el "
        f"*{fecha_str} a las {hora_inicio} hrs* ({servicio_nombre}) ha sido cancelada."
        f"{linea_tel}"
    )

    numero = _formatear_numero_ultramsg(cita.cliente.telefono)
    resultado = _enviar_ultramsg(numero, mensaje)
    if resultado["exito"]:
        logger.info(f"WhatsApp 'cancelada' enviado para cita #{cita.id}.")
    else:
        logger.error(f"Error WhatsApp 'cancelada' cita #{cita.id}: {resultado.get('error')}")
    return resultado
