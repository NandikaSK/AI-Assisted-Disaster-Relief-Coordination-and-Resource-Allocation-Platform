"""Flask application factory for the disaster relief coordination platform."""

from __future__ import annotations

from pathlib import Path

from flask import Flask, request

from app.config import config_by_name
from app.auth.throttle import LoginWindows
from app.extensions import csrf, db, login_manager, migrate
from app.utils.logging_config import configure_logging


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure a Flask application instance."""
    selected_config = config_name or "development"
    app = Flask(__name__, instance_relative_config=True)
    configuration = config_by_name.get(selected_config)
    if configuration is None:
        raise ValueError(f"Unknown configuration: {selected_config}")
    if selected_config == "production":
        configuration.validate()
    app.config.from_object(configuration)
    app.extensions["login_windows"] = LoginWindows()

    if Path(app.config["UPLOAD_FOLDER"]).resolve().is_relative_to(Path(app.static_folder).resolve()):
        raise ValueError("Choose a private UPLOAD_FOLDER outside the public static directory.")
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    configure_logging(app)
    _initialize_extensions(app)
    _register_blueprints(app)
    _register_error_handlers(app)

    @app.after_request
    def response_headers(response):
        if request.endpoint not in {"static", "offline.shell", "offline.worker"}:
            response.cache_control.private = True
            response.cache_control.no_store = True
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if selected_config == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    app.logger.info("Application initialized with %s configuration.", selected_config)
    return app


def _initialize_extensions(app: Flask) -> None:
    """Bind Flask extensions to the application instance."""
    db.init_app(app)
    # Importing model modules ensures migration metadata is complete.
    from app import models as _models  # noqa: F401

    migrate.init_app(app, db, compare_type=True)
    login_manager.init_app(app)
    csrf.init_app(app)


def _register_blueprints(app: Flask) -> None:
    """Register feature blueprints available in the current phase."""
    from app.auth.routes import auth_bp
    from app.dashboard.routes import dashboard_bp
    from app.routes.main import main_bp
    from app.requests.routes import bp as requests_bp
    from app.requests.duplicates import bp as duplicates_bp
    from app.volunteers.routes import bp as volunteer_bp
    from app.resources.routes import bp as resource_bp
    from app.location.routes import bp as location_bp
    from app.routes.notifications import bp as notifications_bp
    from app.routes.offline import bp as offline_bp
    from app.incidents.detail import bp as incidents_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(requests_bp)
    app.register_blueprint(duplicates_bp)
    app.register_blueprint(volunteer_bp)
    app.register_blueprint(resource_bp)
    app.register_blueprint(location_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(offline_bp)
    app.register_blueprint(incidents_bp)

    from app.cli import register_commands

    register_commands(app)


def _register_error_handlers(app: Flask) -> None:
    """Register application-wide, safe error responses."""
    from app.routes.errors import register_error_handlers

    register_error_handlers(app)
