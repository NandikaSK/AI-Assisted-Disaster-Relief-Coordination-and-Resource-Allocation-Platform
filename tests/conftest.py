"""Shared pytest fixtures for the Flask application."""

import pytest

from app import create_app
from app.extensions import db


@pytest.fixture()
def app():
    """Create an isolated test application."""
    application = create_app("testing")
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Provide Flask's HTTP test client."""
    return app.test_client()
