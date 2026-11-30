"""Modelo de administradores y personal del sistema."""

from datetime import datetime, timezone
from typing import Optional

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app import db


class Usuario(UserMixin, db.Model):
    """Representa a un usuario administrativo con acceso al panel de control."""
    __tablename__ = "usuarios"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    _password = db.Column("password_hash", db.String(256), nullable=False)
    rol = db.Column(db.Enum("admin", "empleado"), nullable=False, default="empleado")
    activo = db.Column(db.Boolean, default=True, nullable=False)

    creado_en = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    ultimo_acceso = db.Column(db.DateTime, nullable=True)

    @property
    def password(self) -> str:
        """La contraseña no es legible directamente."""
        raise AttributeError("La contraseña no es legible directamente.")

    @password.setter
    def password(self, plain_text: str):
        """Genera un hash seguro para la contraseña en texto plano."""
        self._password = generate_password_hash(plain_text)

    def verificar_password(self, plain_text: str) -> bool:
        """Verifica si la contraseña ingresada coincide con el hash almacenado."""
        return check_password_hash(self._password, plain_text)

    def es_admin(self) -> bool:
        """Indica si el usuario tiene rol de administrador."""
        return self.rol == "admin"

    def __init__(
        self,
        nombre: str,
        email: str,
        rol: str = "empleado",
        activo: bool = True,
        password: Optional[str] = None,
    ):
        self.nombre = nombre
        self.email = email
        self.rol = rol
        self.activo = activo
        if password:
            self.password = password

    def __repr__(self) -> str:
        return f"<Usuario {self.email} [{self.rol}]>"
