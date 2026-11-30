"""Modelos de Ingresos, Egresos y Categorías Financieras de Caja."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional, Union

from app import db


class CategoriaFinanciera(db.Model):
    """
    Categorías para clasificar ingresos y egresos.
    Ejemplos de ingresos: 'Servicio peluquería', 'Venta producto'.
    Ejemplos de egresos:  'Compra insumos', 'Arriendo', 'Servicios básicos'.
    """
    __tablename__ = "categorias_financieras"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)
    tipo = db.Column(db.Enum("ingreso", "egreso"), nullable=False)

    ingresos = db.relationship("Ingreso", backref="categoria", lazy="dynamic")
    egresos = db.relationship("Egreso", backref="categoria", lazy="dynamic")

    def __init__(self, nombre: str, tipo: str):
        self.nombre = nombre
        self.tipo = tipo

    def __repr__(self) -> str:
        return f"<CategoriaFinanciera {self.nombre} [{self.tipo}]>"


class Ingreso(db.Model):
    """
    Registro de un ingreso de caja.
    Puede estar asociado a una cita (cobro por servicio) o ser independiente.
    """
    __tablename__ = "ingresos"

    id = db.Column(db.Integer, primary_key=True)
    categoria_id = db.Column(db.Integer, db.ForeignKey("categorias_financieras.id"), nullable=True)
    cita_id = db.Column(db.Integer, db.ForeignKey("citas.id"), nullable=True)

    monto = db.Column(db.Numeric(12, 2), nullable=False)
    descripcion = db.Column(db.String(255), nullable=True)
    fecha = db.Column(db.Date, nullable=False, index=True)
    metodo_pago = db.Column(
        db.Enum("efectivo", "transferencia", "debito", "credito", "otro"),
        nullable=False,
        default="efectivo",
    )

    registrado_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=True)
    creado_en = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def __init__(
        self,
        monto: Union[Decimal, float],
        descripcion: Optional[str] = None,
        fecha: Optional[date] = None,
        categoria_id: Optional[int] = None,
        cita_id: Optional[int] = None,
        metodo_pago: str = "efectivo",
        registrado_por_id: Optional[int] = None,
    ):
        self.monto = Decimal(str(monto)) if isinstance(monto, (int, float)) else monto
        self.descripcion = descripcion
        self.fecha = fecha or date.today()
        self.categoria_id = categoria_id
        self.cita_id = cita_id
        self.metodo_pago = metodo_pago
        self.registrado_por_id = registrado_por_id

    def __repr__(self) -> str:
        return f"<Ingreso ${self.monto} {self.fecha}>"


class Egreso(db.Model):
    """Registro de un egreso o gasto operativo del negocio."""
    __tablename__ = "egresos"

    id = db.Column(db.Integer, primary_key=True)
    categoria_id = db.Column(db.Integer, db.ForeignKey("categorias_financieras.id"), nullable=True)

    monto = db.Column(db.Numeric(12, 2), nullable=False)
    descripcion = db.Column(db.String(255), nullable=False)
    fecha = db.Column(db.Date, nullable=False, index=True)
    comprobante = db.Column(db.String(200), nullable=True)  # Número de boleta/factura

    registrado_por_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=True)
    creado_en = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def __init__(
        self,
        monto: Union[Decimal, float],
        descripcion: str,
        fecha: Optional[date] = None,
        categoria_id: Optional[int] = None,
        comprobante: Optional[str] = None,
        registrado_por_id: Optional[int] = None,
    ):
        self.monto = Decimal(str(monto)) if isinstance(monto, (int, float)) else monto
        self.descripcion = descripcion
        self.fecha = fecha or date.today()
        self.categoria_id = categoria_id
        self.comprobante = comprobante
        self.registrado_por_id = registrado_por_id

    def __repr__(self) -> str:
        return f"<Egreso ${self.monto} {self.fecha}>"
