"""Verify transactional decisions, guest tracking, and notification delivery across roles."""

import re

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import EmergencyRequest, Notification, Resource, ResourceAllocation, VolunteerAssignment
from tests.integration.test_requests import detail_from_receipt, payload
from tests.integration.test_resources import confirmation, stock_fields, users
from tests.integration.test_volunteers import profile_fields


def allocate(app, sessions, url, owner):
    assert sessions[owner].post("/resources/new", data=stock_fields()).status_code == 302
    with app.app_context():
        stock_code = db.session.scalar(db.select(Resource.resource_code))
    work = "/resources" + url
    target, fields = confirmation(sessions["authority"].get(work), stock_code)
    assert sessions["authority"].post(target, data=fields).status_code == 302
    assert sessions["authority"].post(target, data=fields).status_code == 302


def test_resource_only_lifecycle_and_private_inbox(app, client):
    sessions = users(app)
    authority, admin = sessions["authority"], sessions["admin"]
    receipt = client.post("/requests/new", data=payload()).location
    url = detail_from_receipt(client, receipt)
    assert b"A new emergency request" in authority.get("/notifications/").data
    assert b"A new emergency request" in admin.get("/notifications/").data
    assert b"A new emergency request" not in sessions["volunteer"].get("/notifications/").data
    assert "/auth/login" in client.get("/notifications/").location
    assert authority.post(url + "/priority", data={"final_priority": "low"}).status_code == 302
    def status(stage, reason=""):
        return authority.post(url + "/status", data={"status": stage, "note": reason}).status_code
    assert status("under_verification") == 302
    assert status("verified", "  ") == status("rejected") == 400
    assert status("verified", "Confirmed by telephone.") == 302
    assert status("in_progress") == 400
    allocate(app, sessions, url, "ngo")
    assert status("in_progress") == status("completed") == 302
    public = client.get(receipt).data
    assert all(x in public for x in (b"Confirmed by telephone.", b"Volunteer/resource assigned", b"Completed", b"Low"))
    assert all(x not in public for x in (b"Reported Person", b"9876543210", b"authority member"))
    inbox = sessions["ngo"].get("/notifications/")
    assert inbox.cache_control.no_store and inbox.data.count(b"Allocation confirmed for") == 1
    assert url.encode() not in inbox.data
    item_url = re.search(rb'action="(/notifications/\d+/read)"', inbox.data)[1].decode()
    assert sessions["donor"].post(item_url).status_code == admin.post(item_url).status_code == 404
    app.config["WTF_CSRF_ENABLED"] = True
    assert sessions["ngo"].post(item_url).status_code == 400
    app.config["WTF_CSRF_ENABLED"] = False
    assert sessions["ngo"].post(item_url).status_code == 302
    assert b"Allocation confirmed" not in sessions["ngo"].get("/notifications/?view=unread").data
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest))
        history = sorted(report.status_history, key=lambda e: e.id)
        assert [e.new_status for e in history] == ["submitted", "under_verification", "verified",
                                                  "assigned", "in_progress", "completed"]
        assert all(e.changed_at and e.changed_by.role == "authority" for e in history[1:])
        assert db.session.scalar(db.select(Notification).where(Notification.is_read)).read_at


def test_rejection_releases_preverification_commitments(app, client):
    sessions = users(app)
    worker, admin = sessions["volunteer"], sessions["admin"]
    assert worker.post("/volunteers/profile", data=profile_fields()).status_code == 302
    receipt = client.post("/requests/new", data=payload(medical=1,rescue=0)).location
    url = detail_from_receipt(client, receipt)
    with app.app_context():
        from app.models import Volunteer
        vid = db.session.scalar(db.select(Volunteer.id))
    assert admin.post(url.replace("/requests/","/volunteers/matches/") + f"/{vid}/approve").status_code == 302
    with app.app_context():
        path = f"/volunteers/assignments/{db.session.scalar(db.select(VolunteerAssignment.id))}/"
    assert b"ready for response" in worker.get("/notifications/").data
    assert worker.post(path + "accept").status_code == 302
    assert b"Volunteer assignment accepted" in admin.get("/notifications/").data
    assert admin.post(path + "verify").status_code == 409
    assert worker.post(path + "start").status_code == 302
    assert worker.post(path + "update", data={"note": "Checking road access"}).status_code == 302
    assert admin.post(url + "/priority", data={"final_priority": "high"}).status_code == 302
    assert b"Approved priority is now high" in worker.get("/notifications/").data
    allocate(app, sessions, url, "donor")
    assert admin.post(url + "/status", data={"status":"under_verification"}).status_code == 302
    assert admin.post(url + "/status", data={"status":"rejected","note":"Reporter withdrew the request."}).status_code == 302
    assert admin.post(url + "/status", data={"status":"verified","note":"Late review"}).status_code == 400
    assert worker.get(url).status_code == 404 and worker.post(path + "finish").status_code == 409
    assert b"Reporter withdrew" in client.get(receipt).data
    assert b"Checking road access" not in client.get(receipt).data
    notices = worker.get("/notifications/").data
    assert b"cancelled following" in notices and b"priority is now high" not in notices
    assert b"allocation was released" in sessions["donor"].get("/notifications/").data
    assert b"allocation was released" not in sessions["ngo"].get("/notifications/").data
    with app.app_context():
        assert db.session.scalar(db.select(Resource)).available_quantity == 10
        assert db.session.scalar(db.select(ResourceAllocation)).status == "cancelled"
        assert db.session.scalar(db.select(VolunteerAssignment)).events[-1].actor.role == "admin"


def test_sync_failure_recipient_and_submission_rollback(app, client):
    sessions = users(app)
    worker = sessions["volunteer"]
    endpoint = "/notifications/sync-failures"
    for role in ("authority", "admin", "ngo", "donor"):
        assert sessions[role].post(endpoint, data={"reason":"server"}).status_code == 403
    assert worker.post(endpoint, data={"reason":"invalid"}).status_code == 400
    for _ in range(2):
        assert worker.post(endpoint, data={"reason":"server", "recipient_id":"1"}).status_code == 204
    assert worker.get("/notifications/").data.count(b"Emergency report synchronization failed.") == 1
    assert b"synchronization failed" not in sessions["admin"].get("/notifications/").data
    other = app.test_client()
    credentials = {"email": "second-volunteer@example.org", "password": "OtherWorker123"}
    assert other.post("/auth/register", data=dict(credentials, full_name="Second Volunteer",
        phone="9123400999", role="volunteer", confirm_password=credentials["password"])).status_code == 302
    assert other.post("/auth/login", data=credentials).status_code == 302
    assert b"synchronization failed" not in other.get("/notifications/").data
    with app.app_context():
        alert_id = db.session.scalar(db.select(Notification.id).filter_by(notification_type="sync_failure"))
    assert other.post(f"/notifications/{alert_id}/read").status_code == 404
    app.config["WTF_CSRF_ENABLED"] = True
    assert worker.post(endpoint, data={"reason":"validation"}).status_code == 400
    app.config["WTF_CSRF_ENABLED"] = False
    reported = worker.post("/requests/new", data=payload()).location
    link = re.search(rb'href="(/requests/receipt/[^"]+)"', worker.get(reported).data)[1].decode()
    assert client.get(link).status_code == 200 and client.get(link + "invalid").status_code == 404
    def fail_notification(mapper, connection, target):
        raise RuntimeError("Notification storage failure")
    event.listen(Notification, "before_insert", fail_notification)
    try:
        with pytest.raises(RuntimeError, match="Notification storage failure"):
            client.post("/requests/new", data=payload())
    finally:
        event.remove(Notification, "before_insert", fail_notification)
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(EmergencyRequest)) == 1
