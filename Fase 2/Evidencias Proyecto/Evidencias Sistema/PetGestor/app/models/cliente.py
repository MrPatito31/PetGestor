"""Modelos de Clientes y Mascotas."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from app import db

ESPECIES_VALIDAS = ("Perro", "Gato", "Otro")


class Cliente(db.Model):
    """Representa a un cliente/tutor de mascotas en el sistema."""
    __tablename__ = "clientes"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    rut = db.Column(db.String(12), unique=True, nullable=False, index=True)
    telefono = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(150), nullable=True)
    telegram_chat_id = db.Column(db.String(50), nullable=True)
    creado_en = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    mascotas = db.relationship("Mascota", backref="cliente", lazy="dynamic", cascade="all, delete-orphan")
    citas = db.relationship("Cita", backref="cliente", lazy="dynamic")
    conversaciones = db.relationship("Conversacion", backref="cliente", lazy="dynamic")

    def __init__(
        self,
        nombre: str,
        rut: str,
        telefono: str,
        email: Optional[str] = None,
        telegram_chat_id: Optional[str] = None,
    ):
        self.nombre = nombre
        self.rut = rut
        self.telefono = telefono
        self.email = email
        self.telegram_chat_id = telegram_chat_id

    def __repr__(self) -> str:
        return f"<Cliente {self.nombre} RUT:{self.rut}>"


class Mascota(db.Model):
    """Representa a una mascota perteneciente a un cliente."""
    __tablename__ = "mascotas"

    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id"), nullable=False)
    nombre = db.Column(db.String(80), nullable=False)
    especie = db.Column(db.Enum(*ESPECIES_VALIDAS), nullable=False, default="Perro")
    raza = db.Column(db.String(80), nullable=True)
    peso_kg = db.Column(db.Numeric(5, 2), nullable=True)
    color = db.Column(db.String(50), nullable=True)
    fecha_nac = db.Column(db.Date, nullable=True)
    notas = db.Column(db.Text, nullable=True)
    creado_en = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    citas = db.relationship("Cita", backref="mascota", lazy="dynamic")

    def __init__(
        self,
        cliente_id: int,
        nombre: str,
        especie: str = "Perro",
        raza: Optional[str] = None,
        peso_kg: Optional[float | Decimal] = None,
        color: Optional[str] = None,
        fecha_nac: Optional[date] = None,
        notas: Optional[str] = None,
    ):
        self.cliente_id = cliente_id
        self.nombre = nombre
        self.especie = especie
        self.raza = raza
        self.peso_kg = peso_kg
        self.color = color
        self.fecha_nac = fecha_nac
        self.notas = notas

    @property
    def dueño(self) -> Optional[Cliente]:
        """Alias de compatibilidad con la relación 'cliente'."""
        return self.cliente

    @property
    def edad_anios(self) -> Optional[int]:
        """Calcula la edad aproximada en años de la mascota si tiene fecha_nac."""
        if not self.fecha_nac:
            return None
        return (datetime.now(timezone.utc).date() - self.fecha_nac).days // 365

    def __repr__(self) -> str:
        return f"<Mascota {self.nombre} ({self.especie})>"
