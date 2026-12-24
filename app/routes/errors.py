"""Application-wide error handlers."""

from flask import Flask, render_template
from werkzeug.exceptions import HTTPException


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
        app.logger.exception("Unhandled server error.")
        return render_template("errors/500.html"), 500
