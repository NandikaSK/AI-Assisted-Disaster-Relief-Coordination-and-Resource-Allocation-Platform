"""Shared pytest fixtures for the Flask application."""

import os
from uuid import uuid4

import pytest
from flask_migrate import upgrade
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app import create_app
from app.config import TestingConfig
from app.extensions import db


@pytest.fixture()
def app(monkeypatch, tmp_path, tmp_path_factory):
    """Use an isolated SQLite database or a fresh schema in an explicit PostgreSQL test database."""
    uri = os.getenv("RELIEF_TEST_POSTGRES_URL")
    engine = None
    if uri:
        url = make_url(uri)
        if url.drivername != "postgresql+psycopg":
            raise ValueError("RELIEF_TEST_POSTGRES_URL requires postgresql+psycopg.")
        engine = create_engine(url)
        schema = "relief_test_" + uuid4().hex
        with engine.begin() as conn:
            conn.execute(CreateSchema(schema))
        monkeypatch.setattr(TestingConfig, "SQLALCHEMY_DATABASE_URI",
                            url.update_query_dict({"options": "-csearch_path=" + schema}))
    else:
        database = tmp_path_factory.mktemp("db") / "test.sqlite"
        monkeypatch.setattr(TestingConfig, "SQLALCHEMY_DATABASE_URI", "sqlite:///" + database.as_posix())
    monkeypatch.setattr(TestingConfig, "UPLOAD_FOLDER", str(tmp_path))
    application = create_app("testing")
    try:
        with application.app_context():
            if engine is not None:
                upgrade()
            else:
                db.create_all()
        yield application
    finally:
        with application.app_context():
            db.session.remove()
            db.engine.dispose()
        if engine is not None:
            with engine.begin() as conn:
                conn.execute(DropSchema(schema, cascade=True))
            engine.dispose()


@pytest.fixture()
def client(app):
    """Provide Flask's HTTP test client."""
    return app.test_client()
