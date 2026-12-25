"""Configuration classes loaded from environment variables."""

from __future__ import annotations

import os
import secrets
import math
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _default_database_url() -> str:
    """Build an absolute SQLite URI suitable for local development."""
    database_path = (PROJECT_ROOT / "instance" / "disaster_relief.db").resolve()
    return f"sqlite:///{database_path.as_posix()}"


def _database_url() -> str:
    """Resolve local SQLite paths while leaving PostgreSQL URLs unchanged."""
    configured_url = os.getenv("DATABASE_URL")
    if not configured_url:
        return _default_database_url()
    if configured_url.startswith("sqlite:///"):
        database_location = configured_url.removeprefix("sqlite:///")
        if database_location and database_location != ":memory:":
            database_path = Path(database_location)
            if not database_path.is_absolute():
                database_path = PROJECT_ROOT / database_path
            return f"sqlite:///{database_path.resolve().as_posix()}"
    return configured_url


def _resolve_path(value: str) -> str:
    """Resolve a configured project-relative path to an absolute path."""
    candidate = Path(value)
    return str(candidate if candidate.is_absolute() else PROJECT_ROOT / candidate)


class BaseConfig:
    """Shared secure defaults for every environment."""

    # A local process receives an ephemeral key if .env is not yet configured.
    # Production must supply SECRET_KEY through its deployment environment.
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_urlsafe(48)
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", 5 * 1024 * 1024))
    UPLOAD_FOLDER = _resolve_path(os.getenv("UPLOAD_FOLDER", "instance/uploads"))
    MODEL_PATH = _resolve_path(os.getenv("MODEL_PATH", "models_artifacts/priority_model.joblib"))
    PRIORITY_MODEL_ENABLED = os.getenv("PRIORITY_MODEL_ENABLED", "false").lower() == "true"
    MATCH_WEIGHTS = {key: float(os.getenv(f"MATCH_WEIGHT_{key.upper()}", default))
                     for key, default in dict(distance=30, skills=30, availability=20,
                                              equipment=10, workload=10).items()}
    if min(MATCH_WEIGHTS.values()) < 0 or not math.isclose(sum(MATCH_WEIGHTS.values()), 100):
        raise ValueError("Volunteer matching weights must be nonnegative and total 100.")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    WTF_CSRF_TIME_LIMIT = 3600


class DevelopmentConfig(BaseConfig):
    """Safe defaults for local development."""

    DEBUG = True


class TestingConfig(BaseConfig):
    """Isolated settings used by automated tests."""

    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite://"


class ProductionConfig(BaseConfig):
    """Production settings; secrets must come from the environment."""

    DEBUG = False
    SESSION_COOKIE_SECURE = True

    @classmethod
    def validate(cls) -> None:
        """Reject unsafe production startup without an explicit secret."""
        if not os.getenv("SECRET_KEY"):
            raise RuntimeError("SECRET_KEY must be set for production.")


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
