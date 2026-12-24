"""Exercise the request workflow through the same HTTP routes as the browser."""

from io import BytesIO

import pytest
from PIL import Image

from app.extensions import db
from app.models import EmergencyRequest, User
from app.models import DuplicateFlag


@pytest.fixture
def sign_in(client, app, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)

    def enter(role, index=1):
        email = f"{role}{index}@example.com"
        with app.app_context():
            user = User(full_name=f"Member {index}", role=role, email=email, phone=f"987654{index:04}")
            user.set_password("ExamplePassword123")
            db.session.add(user)
            db.session.commit()
        client.post("/auth/logout")
        assert client.post("/auth/login", data={"email": email, "password": "ExamplePassword123"}).status_code == 302
    return enter


def payload(**changes):
    fields = dict(affected_person_name="Reported Person", contact_number="9876543210",
                  district="Wayanad", location_description="East entrance", latitude="11.6",
                  longitude="76.1", disaster_type="Flood", description="Water entering building",
                  people_affected=5, children_count=1, elderly_count=1, other_vulnerable_count=1,
                  trapped_count=2, has_medical_emergency="y", reported_severity="High",
                  food=4, water=5, shelter=0, medical=0, rescue=2, required_assistance="Need transport")
    fields.update(changes)
    return fields


def test_volunteer_intake_private_photo_and_authority_review(client, app, sign_in):
    sign_in("volunteer")
    assert client.get("/requests/new").status_code == 200
    image = BytesIO()
    Image.new("RGB", (10, 10), "green").save(image, format="PNG")
    image.seek(0)
    response = client.post("/requests/new", data=payload(image=(image, "original-name.png")))
    assert response.status_code == 302
    url = response.location
    code = url.rsplit("/", 1)[1]
    assert code.encode() in client.get("/requests/").data
    assert b"Reported Person" in client.get(url).data
    photo = client.get(url + "/photo")
    assert photo.status_code == 200 and photo.mimetype == "image/jpeg"
    assert photo.cache_control.no_store
    photo.close()
    assert client.post(url + "/status", data={"status": "verified"}).status_code == 403
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest))
        assert report.submitted_by.role == "volunteer" and report.affected_user_id is None
        assert report.assistance_quantities == {"food": 4, "water": 5, "rescue": 2}
        assert report.trapped_count == 2 and report.people_trapped
        assert report.has_medical_emergency and report.other_vulnerable_count == 1

    sign_in("affected_person", 2)
    assert code.encode() not in client.get("/requests/").data
    assert client.get(url).status_code == client.get(url + "/photo").status_code == 404
    sign_in("authority", 3)
    assert code.encode() in client.get("/requests/").data
    assert client.get(url + "/photo").status_code == 200
    assert client.post(url + "/status", data={"status": "completed"}).status_code == 400
    stages = ["under_verification", "verified", "in_progress", "completed"]
    for stage in stages:
        assert client.post(url + "/status", data={"status": stage, "note": "Reviewed"}).status_code == 302
    assert client.post(url + "/status", data={"status": "completed"}).status_code == 400
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest))
        history = sorted(report.status_history, key=lambda entry: entry.id)
        assert [entry.new_status for entry in history] == ["submitted", *stages]
        assert all(entry.changed_by.role == "authority" and entry.changed_at for entry in history[1:])
        assert report.status == "completed"


def test_self_report_identity_and_distinct_ids(client, app, sign_in):
    sign_in("affected_person")
    urls = [client.post("/requests/new", data=payload(status="verified", affected_user_id=999,
                                                      latitude="", longitude="")).location for _ in range(2)]
    assert len(set(urls)) == 2
    with app.app_context():
        for report in db.session.scalars(db.select(EmergencyRequest)):
            assert report.submitted_by_id == report.affected_user_id
            assert report.status == "submitted" and report.image_filename is None
    assert client.get(urls[0]).status_code == 200


@pytest.mark.parametrize("changes", [
    {"longitude": ""}, {"latitude": "NaN"}, {"trapped_count": 6}, {"other_vulnerable_count": 4},
    {"food": -1}, {"food": 0, "water": 0, "rescue": 0}, {"district": "unknown"},
    {"image": (BytesIO(b"not image data"), "photo.jpg")},
])
def test_invalid_intake_creates_no_report(changes, app, client, sign_in, tmp_path):
    sign_in("affected_person")
    assert client.post("/requests/new", data=payload(**changes)).status_code == 200
    with app.app_context():
        assert db.session.scalar(db.select(EmergencyRequest)) is None
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("role", ["ngo", "donor"])
def test_other_roles_cannot_submit_or_browse(role, sign_in, client):
    assert client.get("/requests/").status_code == 302
    sign_in(role)
    assert client.post("/requests/new", data=payload()).status_code == 403
    assert client.get("/requests/").status_code == 403


def test_authenticated_intake_still_requires_csrf(client, app, sign_in):
    sign_in("affected_person")
    app.config["WTF_CSRF_ENABLED"] = True
    assert client.post("/requests/new", data=payload()).status_code == 400


def test_trained_priority_review_and_override(client, app, sign_in, tmp_path):
    from ml_training.train_priority import synthetic_dataset, train

    metrics = train(synthetic_dataset(), tmp_path)
    assert sum(map(sum, metrics["confusion_matrix"])) == metrics["test_rows"]
    app.config.update(PRIORITY_MODEL_ENABLED=True, MODEL_PATH=str(tmp_path / "priority_model.joblib"))
    sign_in("affected_person")
    url = client.post("/requests/new", data=payload(accessibility="Cut off",
                      final_priority="low", reported_severity="Critical")).location
    assert url and b"Priority review" not in client.get(url).data
    assert client.post(url + "/priority", data={"final_priority": "low"}).status_code == 403
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest))
        assert report.priority_source == "rf-synthetic-v1"
        assert report.recommended_priority == "critical" and report.final_priority is None
        assert report.accessibility == "Cut off" and report.status == "submitted"

    sign_in("authority", 2)
    dashboard = client.get("/dashboard/authority")
    assert b"Critical" in dashboard.data and b"synthetic-data model" in dashboard.data
    assert client.post(url + "/priority", data={"final_priority": "urgent"}).status_code == 400
    for priority in ["critical", "high"]:
        response = client.post(url + "/priority", data={"final_priority": priority}, follow_redirects=True)
        assert response.status_code == 200 and b"Approved priority saved" in response.data
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest))
        assert report.recommended_priority == "critical" and report.final_priority == "high"
        assert report.status == "submitted" and len(report.status_history) == 1
        assert [item.priority for item in report.priority_reviews] == ["critical", "high"]
        assert report.priority_overridden_by.role == "authority" and report.priority_reviewed_at
    app.config["WTF_CSRF_ENABLED"] = True
    assert client.post(url + "/priority", data={"final_priority": "low"}).status_code == 400


@pytest.mark.parametrize("mode", ["missing", "corrupt", "disabled"])
def test_priority_fallback_preserves_submission(mode, client, app, sign_in, tmp_path):
    model_path = tmp_path / "test.joblib"
    if mode == "corrupt":
        model_path.write_bytes(b"broken model")
    app.config.update(MODEL_PATH=str(model_path), PRIORITY_MODEL_ENABLED=mode != "disabled")
    sign_in("volunteer")
    assert client.post("/requests/new", data=payload()).status_code == 302
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest))
        assert report.priority_source == "rules-v1" and report.recommended_priority == "critical"
        assert report.final_priority is None and report.accessibility == "Unknown"


@pytest.mark.parametrize(("role", "decision"), [("authority", "confirmed"), ("admin", "dismissed")])
def test_duplicate_review_round_trip(client, app, sign_in, role, decision):
    queue = "/authority/duplicates/"
    assert client.get(queue).status_code == 302
    sign_in("affected_person")
    first = client.post("/requests/new", data=payload(description="Water entering homes by east school")).location
    sign_in("volunteer", 2)
    second = client.post("/requests/new", data=payload(description="Water entering homes by east school!",
                         affected_person_name="Another household", contact_number="9123456789")).location
    unrelated = client.post("/requests/new", data=payload(description="Bridge collapse blocks trucks")).location
    with app.app_context():
        [flag] = db.session.scalars(db.select(DuplicateFlag)).all()
        assert flag.status == "pending"
        assert flag.request.request_code in second and flag.possible_duplicate.request_code in first
        action = queue + f"{flag.id}/review"
    assert client.get(queue).status_code == 403
    assert client.post(action, data={"decision": decision}).status_code == 403
    assert client.get(first).status_code == 404
    sign_in(role, 3)
    assert b"Review possible duplicates" in client.get("/dashboard/authority").data
    pending = client.get(queue)
    assert first.encode() in pending.data and second.encode() in pending.data
    assert unrelated.encode() not in pending.data and b"Text similarity" in pending.data
    assert pending.cache_control.no_store
    assert client.post(action, data={"decision": "completed"}).status_code == 400
    app.config["WTF_CSRF_ENABLED"] = True
    assert client.post(action, data={"decision": decision}).status_code == 400
    app.config["WTF_CSRF_ENABLED"] = False
    reviewed = client.post(action, data={"decision": decision, "note": "Compared household details"},
                           follow_redirects=True)
    assert reviewed.status_code == 200 and b"Compared household details" in reviewed.data
    assert b"No pending matches" in client.get(queue).data
    assert client.post(action, data={"decision": "dismissed"}).status_code == 409
    with app.app_context():
        [flag] = db.session.scalars(db.select(DuplicateFlag)).all()
        assert flag.status == decision and flag.reviewed_at and flag.reviewed_by.role == role
        reports = db.session.scalars(db.select(EmergencyRequest)).all()
        assert len(reports) == 3
        assert all(r.status == "submitted" and len(r.status_history) == 1 for r in reports)
        assert all(r.recommended_priority and r.final_priority is None for r in reports)


def test_closed_or_old_requests_excluded_at_intake(client, app, sign_in):
    from datetime import timedelta

    sign_in("affected_person")
    for exclusion in ("completed", "rejected", "old"):
        url = client.post("/requests/new", data=payload()).location
        with app.app_context():
            report = db.session.scalar(db.select(EmergencyRequest).where(
                EmergencyRequest.request_code == url.rsplit("/", 1)[1]))
            if exclusion == "old":
                report.submitted_at -= timedelta(days=4)
            else:
                report.status = exclusion
            db.session.commit()
    assert client.post("/requests/new", data=payload()).status_code == 302
    with app.app_context():
        assert db.session.scalar(db.select(DuplicateFlag)) is None
