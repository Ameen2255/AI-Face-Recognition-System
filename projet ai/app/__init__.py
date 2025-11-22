import os

from flask import Flask
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "admin.login"


def create_app():
    """Application factory."""
    from .config import Config

    app = Flask(
        __name__,
        static_folder="static",
        template_folder="templates",
    )
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)

    with app.app_context():
        from . import models  # noqa: F401  (ensure models are registered)

        db.create_all()

        from .routes.admin import admin_bp
        from .routes.live import live_bp

        app.register_blueprint(admin_bp, url_prefix="/admin")
        app.register_blueprint(live_bp, url_prefix="/live")

    return app


@login_manager.user_loader
def load_user(admin_id):
    from .models import Admin

    return Admin.query.get(int(admin_id)) if admin_id else None

