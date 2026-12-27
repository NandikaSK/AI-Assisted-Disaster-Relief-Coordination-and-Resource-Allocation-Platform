"""Application-wide error handlers."""

from flask import Flask, render_template, url_for
from sqlalchemy.exc import OperationalError
from werkzeug.exceptions import HTTPException

from app.extensions import db


def register_error_handlers(app: Flask) -> None:
    """Attach concise and safe HTTP error pages."""

    @app.errorhandler(404)
    def not_found(error: HTTPException):
        return render_template("errors/404.html"), 404

    @app.errorhandler(403)
    def forbidden(error: HTTPException):
        return render_template("errors/403.html"), 403

    @app.errorhandler(413)
    def file_too_large(error: HTTPException):
        return render_template("errors/413.html"), 413

    @app.errorhandler(500)
    def internal_error(error: HTTPException):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    @app.errorhandler(OperationalError)
    def database_unavailable(error):
        # Keep the error response independent of session-backed template context.
        db.session.rollback()
        app.logger.error("Database operation failed (%s).", type(error.orig).__name__)
        return render_template("errors/database.html", offline_url=url_for("offline.shell")), 503, {
            "Cache-Control": "no-store", "Retry-After": "30"}
