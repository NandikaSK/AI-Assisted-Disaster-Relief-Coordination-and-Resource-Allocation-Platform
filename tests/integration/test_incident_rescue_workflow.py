"""One household report through qualified response, incident monitoring and private tracking."""
from app.extensions import db
from app.models import EmergencyRequest, Volunteer, VolunteerAssignment
from tests.integration.test_incidents import publish
from tests.integration.test_requests import payload, detail_from_receipt
from tests.integration.test_resources import users
from tests.integration.test_volunteers import profile_fields


def test_guest_to_verified_incident_and_completed_rescue(app, client):
    accounts = users(app)
    authority = accounts["authority"]
    worker = accounts["volunteer"]
    fields = profile_fields(skills=["First aid", "Rescue support"], assistance_categories=["medical", "rescue"])
    assert worker.post("/volunteers/profile", data=fields).status_code == 302
    receipt = client.post("/requests/new", data=payload(description="വീട്ടിൽ വെള്ളം കയറി")).location
    detail = detail_from_receipt(client, receipt)
    code = detail.rsplit("/", 1)[1]
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest))
        assert report.recommended_priority == "critical" and report.final_priority is None
        vid = db.session.scalar(db.select(Volunteer.id))
    for status in ("under_verification", "verified"):
        assert authority.post(detail+"/status", data={"status":status, "note":"Fictional verification"}).status_code == 302
    incident = publish(accounts)
    assert authority.post(incident+"/requests", data={"action":"link", "code":code}).status_code == 302
    match = "/volunteers/matches/"+code
    assert b"Volunteer Near" in authority.get(match).data
    assert authority.post(f"{match}/{vid}/approve", data={"qualification":"Fictional training reference"}).status_code == 302
    with app.app_context():
        aid = db.session.scalar(db.select(VolunteerAssignment.id))
    for action in ("accept", "start", "finish"):
        assert worker.post(f"/volunteers/assignments/{aid}/{action}").status_code == 302
    assert authority.post(detail+"/status", data={"status":"completed"}).status_code == 302
    assert b"Completed" in client.get(receipt).data
    assert b"Completed" in client.get(incident).data
    assert b"assignment" in worker.get("/notifications/").data.lower()
    assert b"Test river flood" in client.get("/").data
