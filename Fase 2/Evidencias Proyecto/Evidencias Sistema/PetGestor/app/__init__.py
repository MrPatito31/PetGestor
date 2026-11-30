"""App Factory de Flask."""
from flask import Flask, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_caching import Cache
from flask_compress import Compress

from config import ActiveConfig

db = SQLAlchemy()
login_manager = LoginManager()
migrate = Migrate()
cache = Cache()
compress = Compress()


def create_app(config_class=ActiveConfig):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    cache.init_app(app)
    compress.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Debes iniciar sesión para acceder a esta página."
    login_manager.login_message_category = "warning"

    @login_manager.user_loader
    def load_user(user_id):
        from app.models.usuario import Usuario
        # Usar session.get() es más eficiente que query.get() (carga por PK)
        return db.session.get(Usuario, int(user_id))

    # ── Cabeceras de caché HTTP para el navegador ────────────────────────────
    @app.after_request
    def set_cache_headers(response):
        # Para archivos estáticos (imágenes, CSS, JS): permitir caché del navegador
        if request.path.startswith("/static/"):
            # Caché agresivo: 1 año con revalidación condicional (31536000s)
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif "text/html" in response.headers.get("Content-Type", ""):
            # Páginas dinámicas: permitir caché privado corto pero exigir revalidación
            if "Cache-Control" not in response.headers:
                response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    # ── Registrar todos los blueprints (imports centralizados) ────────────────
    from app.routes import (
        auth_bp,
        cliente_bp,
        admin_citas_bp,
        admin_inventario_bp,
        admin_finanzas_bp,
        admin_chat_bp,
        telegram_bp,
    )

    app.register_blueprint(auth_bp,             url_prefix="/auth")
    app.register_blueprint(cliente_bp,          url_prefix="/")
    app.register_blueprint(admin_citas_bp,      url_prefix="/admin/citas")
    app.register_blueprint(admin_inventario_bp, url_prefix="/admin/inventario")
    app.register_blueprint(admin_finanzas_bp,   url_prefix="/admin/finanzas")
    app.register_blueprint(admin_chat_bp,       url_prefix="/admin/chat")
    app.register_blueprint(telegram_bp,         url_prefix="/telegram")

    return app
