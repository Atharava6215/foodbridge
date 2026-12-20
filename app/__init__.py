"""Application factory."""
import os

from flask import Flask, jsonify, render_template, request

from app.extensions import csrf, db, limiter, login_manager, migrate
from config import CONFIG_MAP


def create_app(config_name=None):
    config_name = config_name or os.environ.get("FLASK_CONFIG", "development")
    config_class = CONFIG_MAP[config_name]

    app = Flask(__name__)
    app.config.from_object(config_class)

    # Fail fast if required secrets are missing (no hardcoded credentials)
    if config_name != "testing":
        if not app.config.get("SECRET_KEY"):
            raise RuntimeError("SECRET_KEY is not set. Copy .env.example to .env and fill it in.")
        if not app.config.get("SQLALCHEMY_DATABASE_URI"):
            raise RuntimeError("DATABASE_URL is not set. Check your .env file.")

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Attach extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    # Register all models so tables are known to SQLAlchemy / migrations
    from app import models  # noqa: F401
    from app.models import User

    @login_manager.user_loader
    def load_user(user_id):
        """Called on every request. Deactivated accounts are treated as logged out."""
        try:
            user = db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None
        if user is None or not user.is_active_account:
            return None
        return user

    # Blueprints
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.admin import admin_bp
    from app.routes.ngo import ngo_bp
    from app.routes.user import user_bp
    from app.routes.donations import donation_bp
    from app.routes.requests import request_bp
    from app.routes.wastage import wastage_bp
    from app.routes.complaints import complaints_bp
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(ngo_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(donation_bp)
    app.register_blueprint(request_bp)
    app.register_blueprint(wastage_bp)
    app.register_blueprint(complaints_bp)

    _register_error_handlers(app)
    return app


def _register_error_handlers(app):
    pages = {
        403: ("Access denied", "You do not have permission to open this page."),
        404: ("Page not found", "The page you are looking for does not exist or was moved."),
        413: ("File too large", "The uploaded file is too large (maximum 2 MB)."),
        429: ("Too many attempts", "Please wait a minute and try again."),
        500: ("Something went wrong", "An error occurred on our side. Please try again later."),
    }

    def wants_json():
        return request.path.startswith("/health") or \
            request.accept_mimetypes.best == "application/json"

    def make_handler(code):
        title, message = pages[code]

        def handler(_e):
            if code == 500:
                db.session.rollback()
            if wants_json():
                return jsonify(error=message), code
            return render_template("errors/error.html", code=code,
                                   title=title, message=message), code
        return handler

    for code in pages:
        app.register_error_handler(code, make_handler(code))