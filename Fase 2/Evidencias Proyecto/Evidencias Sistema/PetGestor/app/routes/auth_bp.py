"""Blueprint de autenticación y sesiones de administradores."""

import logging
from datetime import datetime, timezone
from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app import db
from app.models.usuario import Usuario

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__, template_folder="../templates")


def _es_url_segura(target: str) -> bool:
    """Verifica que la URL de redirección sea relativa y segura (evita open redirect)."""
    if not target:
        return False
    parsed = urlsplit(target)
    # Debe ser relativa a la raíz sin esquema ni dominio externo
    return not parsed.netloc and target.startswith("/") and not target.startswith("//")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Inicio de sesión para administradores."""
    if current_user.is_authenticated:
        return redirect(url_for("admin_citas.index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        usuario = Usuario.query.filter_by(email=email, activo=True).first()
        if usuario and usuario.verificar_password(password):
            usuario.ultimo_acceso = datetime.now(timezone.utc)
            db.session.commit()
            login_user(usuario, remember=False)
            logger.info(f"Sesión iniciada con éxito por '{usuario.email}' (ID #{usuario.id}).")
            flash(f"¡Bienvenido, {usuario.nombre}!", "success")

            next_page = request.args.get("next")
            if next_page and _es_url_segura(next_page):
                return redirect(next_page)
            return redirect(url_for("admin_citas.index"))

        logger.warning(f"Intento fallido de inicio de sesión para el correo '{email}'.")
        flash("Correo o contraseña incorrectos.", "danger")

    return render_template("auth/login.html")


@auth_bp.route("/logout")
@login_required
def logout():
    """Cierre de sesión de administradores."""
    usuario_nombre = current_user.nombre if current_user.is_authenticated else "Usuario"
    logout_user()
    logger.info(f"Sesión cerrada por {usuario_nombre}.")
    flash("Sesión cerrada correctamente.", "info")
    return redirect(url_for("auth.login"))
