"""Capa de servicios (lógica de negocio) — importar aquí para acceso centralizado."""

from app.services import chat_service
from app.services import citas_service
from app.services import finanzas_service
from app.services import inventario_service
from app.services import peinado_ia_service
from app.services import telegram_service
from app.services import whatsapp_service

__all__ = [
    "chat_service",
    "citas_service",
    "finanzas_service",
    "inventario_service",
    "peinado_ia_service",
    "telegram_service",
    "whatsapp_service",
]
