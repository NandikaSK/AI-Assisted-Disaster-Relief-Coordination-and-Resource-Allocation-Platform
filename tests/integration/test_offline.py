"""Exercise sync through real Flask forms, transactions, and account boundaries."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import EmergencyRequest, RequestStatusHistory, SyncReceipt, User
from tests.integration.test_requests import payload, voice_clip


def envelope(**changes):
    return {"client_id": str(uuid4()), "owner": "guest", "mode": "written", **changes}


def test_lost_confirmation_payload_conflicts_and_retired_reports(client, app):
    data = payload(**envelope())
    endpoint = "/offline/submissions"
    first = client.post(endpoint, data=data)
    assert first.status_code == 201
    again = client.post(endpoint, data=data)
    assert again.status_code == 200 and again.json == first.json
    assert client.get(again.json["location"]).status_code == 200
    assert client.post(endpoint, data=data | {"people_affected": 9}).status_code == 409
    assert client.post(endpoint, data=data | {"client_id": "invalid"}).status_code == 400
    assert client.post(endpoint, data=data | {"latitude": 100}).status_code == 422
    with app.app_context():
        assert db.session.query(RequestStatusHistory).count() == 1
        report = db.session.scalar(db.select(EmergencyRequest))
        assert report.client_request_id == data["client_id"]
        db.session.delete(report)
        db.session.commit()
    assert client.post(endpoint, data=data).status_code == 410
    with app.app_context():
        assert db.session.query(EmergencyRequest).count() == 0 and db.session.query(SyncReceipt).count() == 1


def test_voice_retry_session_changes_csrf_and_private_shell(client, app, tmp_path):
    app.config.update(WTF_CSRF_ENABLED=True, UPLOAD_FOLDER=str(tmp_path))
    with app.app_context():
        volunteer = User(role="volunteer", full_name="Private Test Volunteer", email="sync@example.org", phone="9123400001")
        volunteer.set_password("TestPassword123")
        donor = User(role="donor", full_name="Contributor", email="donor@example.org", phone="9123400002")
        donor.set_password("TestPassword123")
        db.session.add_all([volunteer, donor])
        db.session.commit()
    def token():
        info = client.get("/offline/session")
        assert info.cache_control.no_store
        return {"X-CSRFToken": info.json["csrf"]}
    def login(email):
        assert client.post("/auth/login", data={"email": email, "password": "TestPassword123"}, headers=token()).status_code == 302
    login("sync@example.org")
    owner = client.get("/offline/session").json["owner"]
    shell = client.get("/offline/?mode=voice")
    assert b"csrf_token" not in shell.data and b"Private Test Volunteer" not in shell.data
    assert b"csrf_token" not in client.get("/offline/").data
    data = envelope(mode="voice", owner=owner)
    def post(headers=None):
        return client.post("/offline/submissions", data=data | {"voice": voice_clip()}, headers=headers)
    assert post().status_code == 400
    first = post(token())
    assert first.status_code == 201 and post(token()).json == first.json
    assert len(list(tmp_path.iterdir())) == 1
    client.post("/auth/logout", headers=token())
    assert post(token()).status_code == 403
    login("donor@example.org")
    assert post(token()).status_code == 403


def test_simultaneous_retries_create_one_report(tmp_path, monkeypatch):
    monkeypatch.setattr(TestingConfig, "SQLALCHEMY_DATABASE_URI", "sqlite:///" + (tmp_path/"sync.db").as_posix())
    app = create_app("testing")
    with app.app_context():
        db.create_all()
    data, gate = payload(**envelope()), Barrier(2)
    def submit(_):
        with app.test_client() as client:
            gate.wait(timeout=10)
            response = client.post("/offline/submissions", data=data)
            return response.status_code, response.json["request_code"]
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, range(2)))
        assert sorted(status for status, code in results) == [200, 201]
        assert len({code for status, code in results}) == 1
    finally:
        with app.app_context():
            db.session.remove()
            db.engine.dispose()
