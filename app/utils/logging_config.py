"""Logging setup shared by local and deployed application instances."""

from __future__ import annotations

import logging
from logging import Formatter, StreamHandler

from flask import Flask
from flask.logging import default_handler


def configure_logging(app: Flask) -> None:
    """Configure structured console logging once per application instance."""
    if any(handler.name == "relief_console" for handler in app.logger.handlers):
        return

    if default_handler in app.logger.handlers:
        app.logger.removeHandler(default_handler)

    handler = StreamHandler()
    handler.name = "relief_console"
    handler.setFormatter(
        Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )
    handler.setLevel(logging.INFO)
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.DEBUG if app.debug else logging.INFO)
