"""WSGI entry point for a production server."""

import os

from app import create_app


app = create_app(os.getenv("FLASK_ENV", "production"))
