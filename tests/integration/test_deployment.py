"""Deployment checks use private temporary storage and loopback HTTP."""

import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from sqlalchemy.exc import OperationalError

from app import create_app
from app.config import ProductionConfig, TestingConfig, _database_url


def test_production_requires_secret_and_database(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        ProductionConfig.validate()
    monkeypatch.setenv("SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        ProductionConfig.validate()
    for scheme in ("postgres", "postgresql", "postgresql+psycopg"):
        monkeypatch.setenv("DATABASE_URL", f"{scheme}://localhost/relief")
        assert _database_url() == "postgresql+psycopg://localhost/relief"


def test_upload_directory_must_be_private(app, monkeypatch):
    monkeypatch.setattr(TestingConfig, "UPLOAD_FOLDER", app.static_folder)
    with pytest.raises(ValueError, match="private UPLOAD_FOLDER"):
        create_app("testing")


def test_database_failure_has_safe_response(app, client):
    @app.get("/test-storage-outage")
    def outage():
        raise OperationalError("query", {}, Exception("private diagnostic"))

    response = client.get("/test-storage-outage")
    assert response.status_code == 503 and response.cache_control.no_store
    assert b"private diagnostic" not in response.data
    assert b'href="/offline/"' in response.data


def test_migrated_production_entrypoint_over_http(tmp_path):
    env = dict(os.environ, FLASK_ENV="development", SECRET_KEY=secrets.token_urlsafe(48),
               DATABASE_URL="sqlite:///" + (tmp_path / "deployment.db").as_posix(),
               UPLOAD_FOLDER=str(tmp_path / "private"), TRUSTED_HOSTS="127.0.0.1")
    def migrate(*args):
        subprocess.run([sys.executable, "-m", "flask", "--app", "wsgi:app", "db", *args],
                       env=env, check=True, timeout=60)
    migrate("upgrade", "a7799ff3da9f")
    with closing(sqlite3.connect(tmp_path / "deployment.db")) as legacy:
        legacy.executescript("""
            INSERT INTO users (id, full_name, email, phone, password_hash, role, created_at, updated_at)
            VALUES (1,'Legacy reporter','legacy@example.org','9123400000','unused','affected_person',
                    CURRENT_TIMESTAMP,CURRENT_TIMESTAMP);
            INSERT INTO emergency_requests (id,request_code,submitted_by_id,affected_person_name,contact_number,
                disaster_type,description,district,location_description,reported_severity,required_assistance,
                submitted_at,updated_at) VALUES (1,'legacy-report',1,'Reporter','9123400000','Flood','Test report',
                'Wayanad','School','High','Water',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP);
            INSERT INTO request_status_history (request_id,new_status,changed_by_id,changed_at)
            VALUES (1,'submitted',1,CURRENT_TIMESTAMP);
        """)
    migrate("upgrade")
    migrate("check")
    with closing(sqlite3.connect(tmp_path / "deployment.db")) as upgraded:
        assert upgraded.execute("PRAGMA foreign_key_check").fetchall() == []
        assert upgraded.execute("""
            SELECT r.request_code,h.new_status,u.role FROM request_status_history h
            JOIN emergency_requests r ON r.id=h.request_id JOIN users u ON u.id=h.changed_by_id
        """).fetchall() == [("legacy-report", "submitted", "affected_person")]
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    server = subprocess.Popen([sys.executable, "-m", "waitress", f"--listen=127.0.0.1:{port}",
                               "--url-scheme=https", "wsgi:app"], env=env)
    try:
        deadline = time.monotonic() + 30
        while True:
            try:
                with urlopen(base + "/", timeout=3) as home:
                    assert home.status == 200 and b"Register an emergency" in home.read()
                break
            except URLError:
                if server.poll() is not None or time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        with urlopen(base + "/dashboard/authority", timeout=5) as restricted:
            assert "/auth/login" in restricted.geturl()
            assert restricted.headers["Strict-Transport-Security"]
            assert "no-store" in restricted.headers["Cache-Control"]
            cookie = restricted.headers["Set-Cookie"]
            assert all(flag in cookie for flag in ("Secure", "HttpOnly", "SameSite=Lax"))
        with urlopen(base + "/static/manifest.json", timeout=5) as manifest:
            assert manifest.status == 200 and b"icons" in manifest.read()
    finally:
        server.terminate()
        server.wait(timeout=10)
