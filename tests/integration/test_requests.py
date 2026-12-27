"""Exercise the request workflow through the same HTTP routes as the browser."""

from io import BytesIO
import re
import wave

import pytest
from PIL import Image

from app.extensions import db
from app.models import EmergencyRequest, User, Volunteer, VolunteerAssignment
from app.models import DuplicateFlag


@pytest.fixture(autouse=True)
def private_uploads(app, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)


@pytest.fixture
def sign_in(client, app):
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


def voice_clip():
    clip = BytesIO()
    with wave.open(clip, "wb") as output:
        output.setparams((1, 2, 16000, 1600, "NONE", "not compressed"))
        output.writeframes(bytes(3200))
    clip.seek(0)
    return clip, "message.wav"


def detail_from_receipt(client, receipt):
    assert receipt.startswith("/requests/receipt/")
    response = client.get(receipt)
    assert response.status_code == 200 and response.cache_control.no_store
    code = re.search(rb"<code>([0-9a-f]{32})</code>", response.data)[1].decode()
    return "/requests/" + code


def test_voice_only_intake_review_and_dispatch(client, app, sign_in):
    path = "/requests/new?mode=voice"
    page = client.get(path)
    assert b"Record and send voice report" in page.data and b'name="contact_number"' not in page.data
    sign_in("volunteer", 4)
    with app.app_context():
        user = db.session.scalar(db.select(User).filter_by(role="volunteer"))
        db.session.add(Volunteer(user=user, skills=["First aid"], assistance_categories=["medical"], is_available=True))
        db.session.commit()
    client.post("/auth/logout")
    receipt = client.post(path, data={"voice": voice_clip()}).location
    details = detail_from_receipt(client, receipt)
    assert "/auth/login" in client.get(details + "/voice").location
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest))
        assert report.voice_only and report.status == "submitted" and report.voice_filename
        assert all(value is None for value in (report.people_affected, report.children_count,
            report.has_medical_emergency, report.contact_number, report.district, report.reported_severity,
            report.medical_required, report.recommended_priority, report.assistance_quantities))
        assert not report.volunteer_assignments
    sign_in("authority", 2)
    assert b"Voice-only report" in client.get("/dashboard/authority").data
    assert b"Save needs and match volunteers" in client.get(details).data
    with client.get(details + "/voice") as response:
        assert response.mimetype == "audio/wav" and response.data.startswith(b"RIFF")
    assert client.post(details + "/voice-needs", data={"categories": "unknown"}).status_code == 400
    assert client.post(details + "/voice-needs", data={"categories": "medical"}).status_code == 302
    assert client.post(details + "/voice-needs", data={"categories": "medical"}).status_code == 409
    with app.app_context():
        vid = db.session.scalar(db.select(Volunteer.id))
    assert client.post(details.replace("/requests/", "/volunteers/matches/") + f"/{vid}/approve").status_code == 302
    client.post("/auth/logout")
    client.post("/auth/login", data={"email":"volunteer4@example.com", "password":"ExamplePassword123"})
    assert b"Voice-only emergency report" in client.get("/volunteers/assignments").data
    assert client.post(details + "/voice-needs", data={"categories":"rescue"}).status_code == 403
    with client.get(details + "/voice") as response:
        assert response.status_code == 200


def test_voice_only_requires_valid_recording_and_csrf(client, app, tmp_path):
    path = "/requests/new?mode=voice"
    assert b"Record or attach" in client.post(path, data={}).data
    assert b"readable PCM" in client.post(path, data={"voice": (BytesIO(b"bad"), "fake.wav")}).data
    assert not list(tmp_path.iterdir())
    assert client.post("/requests/new", data={"voice": voice_clip()}).status_code == 200
    with app.app_context():
        assert db.session.scalar(db.select(EmergencyRequest)) is None
    app.config["WTF_CSRF_ENABLED"] = True
    assert client.post(path, data={"voice": voice_clip()}).status_code == 400
    token = re.search(rb'name="csrf_token"[^>]*value="([^"]+)"', client.get(path).data)[1].decode()
    response = client.post(path, data={"voice": voice_clip(), "csrf_token": token})
    assert response.location.startswith("/requests/receipt/")
    second = client.post(path, data={"voice": voice_clip(), "csrf_token": token,
                                     "latitude": "11.612345", "longitude": "76.123456"})
    assert second.location.startswith("/requests/receipt/")
    assert b"11.612345" not in client.get(second.location).data
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest).where(EmergencyRequest.latitude.is_not(None)))
        assert report.voice_only and float(report.longitude) == 76.123456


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

    sign_in("volunteer", 2)
    assert code.encode() not in client.get("/requests/").data
    assert client.get(url).status_code == client.get(url + "/photo").status_code == 404
    sign_in("authority", 3)
    assert code.encode() in client.get("/requests/").data
    assert client.get(url + "/photo").status_code == 200
    assert client.post(url + "/status", data={"status": "completed"}).status_code == 400
    stages = ["under_verification", "verified"]
    for stage in stages:
        assert client.post(url + "/status", data={"status": stage, "note": "Reviewed"}).status_code == 302
    assert client.post(url + "/status", data={"status": "completed"}).status_code == 400
    assert client.post(url + "/status", data={"status": "in_progress"}).status_code == 400
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest))
        history = sorted(report.status_history, key=lambda entry: entry.id)
        assert [entry.new_status for entry in history] == ["submitted", *stages]
        assert all(entry.changed_by.role == "authority" and entry.changed_at for entry in history[1:])
        assert report.status == "verified"


def test_guest_receipts_and_distinct_ids(client, app):
    assert b"Register an emergency" in client.get("/").data
    assert client.get("/requests/new").status_code == 200
    urls = [client.post("/requests/new", data=payload(status="verified", affected_user_id=999,
                                                      latitude="", longitude="")).location for _ in range(2)]
    assert len(set(urls)) == 2
    with app.app_context():
        for report in db.session.scalars(db.select(EmergencyRequest)):
            assert report.submitted_by_id is None and report.affected_user_id is None
            assert report.status_history[0].changed_by_id is None
            assert report.status == "submitted" and report.image_filename is None
        assert db.session.scalar(db.select(User)) is None
    details = detail_from_receipt(client, urls[0])
    receipt = client.get(urls[0]).data
    assert b"Reported Person" not in receipt and b"9876543210" not in receipt and b"East entrance" not in receipt
    assert client.get(urls[0] + "bad").status_code == 404
    for path in (details, details + "/voice", details + "/photo", "/requests/"):
        assert "/auth/login" in client.get(path).location


@pytest.mark.parametrize("changes", [
    {"longitude": ""}, {"latitude": "NaN"}, {"trapped_count": 6}, {"other_vulnerable_count": 4},
    {"food": -1}, {"food": 0, "water": 0, "rescue": 0}, {"district": "unknown"},
    {"image": (BytesIO(b"not image data"), "photo.jpg")},
    {"voice": (BytesIO(b"invalid audio"), "message.wav"), "description": ""},
    {"description": "", "required_assistance": ""},
])
def test_invalid_intake_creates_no_report(changes, app, client, tmp_path):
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


def test_public_intake_requires_csrf(client, app):
    app.config["WTF_CSRF_ENABLED"] = True
    assert client.post("/requests/new", data=payload()).status_code == 400
    page = client.get("/requests/new")
    token = re.search(rb'name="csrf_token"[^>]*value="([^"]+)"', page.data)[1].decode()
    assert client.post("/requests/new", data=payload(csrf_token=token)).location.startswith("/requests/receipt/")


def test_trained_priority_review_and_override(client, app, sign_in, tmp_path):
    from ml_training.train_priority import synthetic_dataset, train

    metrics = train(synthetic_dataset(), tmp_path)
    assert sum(map(sum, metrics["confusion_matrix"])) == metrics["test_rows"]
    app.config.update(PRIORITY_MODEL_ENABLED=True, MODEL_PATH=str(tmp_path / "priority_model.joblib"))
    receipt = client.post("/requests/new", data=payload(accessibility="Cut off",
                      final_priority="low", reported_severity="Critical")).location
    url = detail_from_receipt(client, receipt)
    assert b"Priority review" not in client.get(receipt).data
    assert "/auth/login" in client.post(url + "/priority", data={"final_priority": "low"}).location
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
    first = detail_from_receipt(client, client.post("/requests/new",
                                data=payload(description="Water entering homes by east school")).location)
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
        assert len(reports) == (2 if decision == "confirmed" else 3)
        assert all(r.status == "submitted" and len(r.status_history) == 1 for r in reports)
        assert all(r.recommended_priority and r.final_priority is None for r in reports)
    assert client.get(first).status_code == 200
    assert client.get(second).status_code == (404 if decision == "confirmed" else 200)


def test_private_voice_dispatch_and_duplicate_removal(client, app, sign_in, tmp_path):
    sign_in("volunteer", 4)
    with app.app_context():
        user = db.session.scalar(db.select(User).filter_by(role="volunteer"))
        db.session.add(Volunteer(user=user, skills=["Rescue support"], assistance_categories=["rescue"],
                                 workload_limit=3, is_available=True))
        db.session.commit()
    client.post("/auth/logout")
    original = detail_from_receipt(client, client.post("/requests/new", data=payload(
        voice=voice_clip(), description="", required_assistance="")).location)
    for _ in range(2):
        receipt = client.post("/requests/new", data=payload(voice=voice_clip())).location
        newer = detail_from_receipt(client, receipt)
    sign_in("authority", 8)
    with app.app_context():
        codes = db.session.scalars(db.select(EmergencyRequest.request_code)).all()
        vid = db.session.scalar(db.select(Volunteer.id))
    for code in codes:
        assert client.post(f"/volunteers/matches/{code}/{vid}/approve", data={"qualification":"Training reference checked"}).status_code == 302
    def login(email):
        client.post("/auth/logout")
        assert client.post("/auth/login", data=dict(email=email,password="ExamplePassword123")).status_code == 302
    login("volunteer4@example.com")
    assert newer.rsplit("/", 1)[1].encode() in client.get("/volunteers/assignments").data
    for url in (original, newer):
        with client.get(url + "/voice") as response:
            assert response.status_code == 200 and response.mimetype == "audio/wav"
            assert response.cache_control.no_store and response.data[:4] == b"RIFF"
    sign_in("volunteer", 5)
    assert client.get(newer + "/voice").status_code == 404
    sign_in("admin", 6)
    with client.get(newer + "/voice") as response:
        assert response.status_code == 200
    with app.app_context():
        [flag] = db.session.scalars(db.select(DuplicateFlag)).all()
        action = f"/authority/duplicates/{flag.id}/review"
        filename = flag.request.voice_filename
        assignment_id = flag.request.volunteer_assignments[0].id
        survivor = flag.possible_duplicate.request_code
    assert client.post(action, data={"decision": "confirmed"}).status_code == 302
    assert not (tmp_path / filename).exists()
    assert len(list(tmp_path.glob("*.wav"))) == 2
    assert client.get(newer).status_code == client.get(newer + "/voice").status_code == 404
    assert client.get(receipt).status_code == 404
    assert survivor.encode() in client.get("/requests/").data
    with app.app_context():
        assert db.session.get(VolunteerAssignment, assignment_id) is None
    login("volunteer4@example.com")
    inbox = client.get("/volunteers/assignments").data
    assert newer.rsplit("/", 1)[1].encode() not in inbox and survivor.encode() in inbox
    assert client.get(newer + "/voice").status_code == 404
    assert client.post(f"/volunteers/assignments/{assignment_id}/accept").status_code == 404


def test_closed_or_old_requests_excluded_at_intake(client, app):
    from datetime import timedelta

    for exclusion in ("completed", "rejected", "old"):
        url = detail_from_receipt(client, client.post("/requests/new", data=payload()).location)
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
