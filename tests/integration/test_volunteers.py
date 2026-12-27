"""Test dispatch and access through separate volunteer and reviewer sessions."""

import pytest
import re

from app.extensions import db
from app.models import EmergencyRequest, User, Volunteer, VolunteerAssignment


def profile_fields(**changes):
    return dict(full_name="Volunteer Near", phone="9876543210", district="Wayanad",
        location_description="School", latitude="11.60", longitude="76.10",
        skills=["First aid"], equipment=["First aid kit"], assistance_categories=["medical"],
        experience_years="2", vehicle_information="Van", is_available="y", workload_limit="1") | changes


@pytest.fixture
def dispatch(app):
    sessions = {}
    for i, role in enumerate(("volunteer", "authority", "donor", "volunteer")):
        email = f"member{i}@example.com"
        phone = f"912340000{i}"
        client = app.test_client()
        if role == "volunteer":
            registered = client.post("/auth/register", data=dict(full_name=f"Member {i}", email=email,
                phone=phone, role=role, password="ExamplePassword123", confirm_password="ExamplePassword123"))
            assert registered.status_code == 302
        else:
            with app.app_context():
                user = User(full_name=role, email=email, phone=phone, role=role)
                user.set_password("ExamplePassword123")
                db.session.add(user)
                db.session.commit()
        assert client.post("/auth/login", data=dict(email=email,password="ExamplePassword123")).status_code == 302
        sessions[i] = client
    with app.app_context():
        authority = db.session.scalar(db.select(User).filter_by(role="authority"))
        for code in ["report1", "report2"]:
            db.session.add(EmergencyRequest(request_code=code, submitted_by_id=authority.id,
                affected_person_name="Resident", contact_number="9876543211", disaster_type="Flood",
                description="Medical support needed", district="Wayanad", location_description="School",
                latitude=11.60, longitude=76.10, required_assistance="Medical aid",
                reported_severity="High", medical_required=True, status="completed"))
        db.session.commit()
    return sessions


def open_report(app, code, status="verified"):
    with app.app_context():
        db.session.scalar(db.select(EmergencyRequest).filter_by(request_code=code)).status = status
        db.session.commit()


def test_profile_matching_approval_and_progress(app, dispatch):
    owner, authority, outsider, second = dispatch.values()
    profile = "/volunteers/profile"
    matches = "/volunteers/matches/report1"
    assert owner.get(profile).status_code == 200
    assert outsider.get(profile).status_code == 403
    assert owner.get(matches).status_code == 403
    invalid = owner.post(profile, data=profile_fields(longitude="", skills=["Unknown"]))
    assert invalid.status_code == 200 and b"Enter both coordinates" in invalid.data
    assert owner.post(profile, data=profile_fields()).status_code == 302
    assert second.post(profile, data=profile_fields(full_name="Volunteer Far", phone="9876543212",
                       longitude="77.10", equipment=[])).status_code == 302
    open_report(app, "report1")
    open_report(app, "report2")
    with app.app_context():
        v = db.session.scalar(db.select(Volunteer).join(User).where(User.phone == "9876543210"))
        vid = v.id
        assert v.vehicle_information == "Van" and v.experience_years == 2
        assert v.skills == ["First aid"] and v.equipment == ["First aid kit"]
        assert db.session.scalar(db.select(VolunteerAssignment)) is None
    ranked = authority.get(matches)
    assert ranked.status_code == 200 and ranked.data.index(b"Volunteer Near") < ranked.data.index(b"Volunteer Far")
    approve = matches + f"/{vid}/approve"
    assert outsider.post(approve).status_code == 403
    app.config["WTF_CSRF_ENABLED"] = True
    assert authority.post(approve).status_code == 400
    app.config["WTF_CSRF_ENABLED"] = False
    assert authority.post(approve).status_code == 302
    assert authority.post(approve).status_code == 409
    assert authority.post(approve.replace("report1", "report2")).status_code == 409
    with app.app_context():
        item = db.session.scalar(db.select(VolunteerAssignment))
        action = f"/volunteers/assignments/{item.id}/"
        assert item.status == "approved" and item.approved_by.role == "authority"
        assert float(item.recommendation_score) == 100 and len(item.recommendation_reasons) == 5
        assert item.request.status == "assigned"
    assert owner.get("/requests/report1").status_code == 200
    assert second.get("/requests/report1").status_code == 404
    assert second.post(action+"accept").status_code == 404
    assert owner.post(action+"finish").status_code == 409
    assert owner.post(action+"accept").status_code == 302
    assert owner.post(action+"start").status_code == 302
    assert authority.post("/requests/report1/status", data={"status":"completed"}).status_code == 409
    assert owner.post(action+"update", data={"note":"Arrived at school"}).status_code == 302
    assert owner.post(action+"finish", data={"note":"Assistance delivered"}).status_code == 302
    assert owner.get("/requests/report1").status_code == 404
    assert owner.get("/volunteers/assignments").status_code == 200
    assert b"Arrived at school" in authority.get(matches).data
    assert authority.post("/requests/report1/status", data={"status":"completed"}).status_code == 302
    assert b"report2" not in owner.get("/volunteers/assignments").data
    assert authority.post(approve.replace("report1","report2")).status_code == 302
    assert authority.post(action+"finish").status_code == 409


def test_rescue_skill_and_food_only_profile_can_be_corrected(app, dispatch):
    owner, authority, _, _ = dispatch.values()
    open_report(app, "report1", "submitted")
    matches = "/volunteers/matches/report1"
    profile = "/volunteers/profile"
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest).filter_by(request_code="report1"))
        report.medical_required = False
        report.rescue_required = True
        volunteer = db.session.scalar(db.select(Volunteer).join(User).where(User.email == "member0@example.com"))
        volunteer.is_available = True
        volunteer.skills = ["Rescue support"]
        volunteer.assistance_categories = ["food"]
        vid = volunteer.id
        db.session.commit()

    approve = f"{matches}/{vid}/approve"
    assert "Rescue — Rescue support" in authority.get(matches).get_data(as_text=True)
    assert authority.post(approve).status_code == 409
    assert b"Review your volunteer profile" in owner.get("/volunteers/assignments").data
    fields = profile_fields(skills=["Rescue support"], assistance_categories=["food"])
    assert b"matches your skills" in owner.post(profile, data=fields).data
    fields["assistance_categories"] = ["rescue"]
    assert owner.post(profile, data=fields).status_code == 302
    assert b"Automatically assigned" not in authority.get(matches).data
    assert authority.post(approve).status_code == 400
    assert authority.post(approve, data={"qualification":"Training checked by coordinator"}).status_code == 302
    inbox = owner.get("/volunteers/assignments")
    assert b"report1" in inbox.data and b"Accept" in inbox.data


def test_dispatch_and_acceptance_precede_verification(app, dispatch):
    volunteer, authority, _, _ = dispatch.values()
    open_report(app, "report1", "submitted")
    fields = profile_fields(skills=["First aid", "Rescue support"], assistance_categories=["medical", "rescue"],
                            equipment=["First aid kit", "Rescue kit"], other_skills="Interpreting\nChild care")
    assert volunteer.post("/volunteers/profile", data=fields).status_code == 302
    page = volunteer.get("/volunteers/profile")
    assert b'type="checkbox" name="skills"' in page.data and b"Interpreting" in page.data
    with app.app_context():
        vid = db.session.scalar(db.select(Volunteer.id).join(User).where(User.phone=="9876543210"))
        assert db.session.scalar(db.select(VolunteerAssignment)) is None
    assert authority.post(f"/volunteers/matches/report1/{vid}/approve").status_code == 302
    details = "/requests/report1"
    matches = "/volunteers/matches/report1"
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest).filter_by(request_code="report1"))
        [assignment] = report.volunteer_assignments
        assert assignment.volunteer.skills == ["First aid", "Rescue support", "Interpreting", "Child care"]
        assert assignment.events[0].actor.role == "authority"
        action = f"/volunteers/assignments/{assignment.id}/"
    assert volunteer.post(action + "verify").status_code == 409
    assert volunteer.post(action + "accept").status_code == 302
    assert volunteer.post(action + "start").status_code == 302
    assert authority.post(action + "verify").status_code == 409
    for next_status in ("under_verification", "verified"):
        page = authority.get(details)
        assert matches.encode() in page.data
        assert b'id="request-status"' in page.data
        direct = authority.get(matches)
        assert b"Volunteer Near" in direct.data
        assert authority.post(details + "/status", data={"status": next_status, "note": "Confirmed with reporter."}).status_code == 302
    assert matches.encode() in authority.get(details).data
    assert b"Volunteer Near" in authority.get(matches).data
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest).filter_by(request_code="report1"))
        assert report.status == "in_progress"
        assert [e.new_status for e in report.status_history][-3:] == ["verified", "assigned", "in_progress"]


def test_other_acceptances_exclude_self_and_cancelled_volunteers(app, dispatch):
    first, authority, _, second = dispatch.values()
    open_report(app, "report1", "submitted")
    first.post("/volunteers/profile", data=profile_fields())
    second.post("/volunteers/profile", data=profile_fields(full_name="Second Responder", phone="9876543212"))
    with app.app_context():
        first_id = db.session.scalar(db.select(Volunteer.id).join(User).where(User.phone == "9876543210"))
        volunteer_id = db.session.scalar(db.select(Volunteer.id).join(User).where(User.phone == "9876543212"))
    assert authority.post(f"/volunteers/matches/report1/{first_id}/approve").status_code == 302
    assert authority.post(f"/volunteers/matches/report1/{volunteer_id}/approve").status_code == 302
    with app.app_context():
        assignments = db.session.scalars(db.select(VolunteerAssignment).order_by(VolunteerAssignment.id)).all()
        first_path, second_path = [f"/volunteers/assignments/{item.id}/" for item in assignments]
    def other_count(client, expected):
        inbox = client.get("/volunteers/assignments").data
        assert f"Other volunteers who accepted this task: <strong>{expected}</strong>".encode() in inbox
    other_count(first, 0)
    assert first.post(first_path + "accept").status_code == 302
    other_count(first, 0)
    other_count(second, 1)
    assert second.post(second_path + "accept").status_code == 302
    assert second.post(second_path + "start").status_code == 302
    other_count(first, 1)
    assert b"Second Responder" not in first.get("/volunteers/assignments").data
    assert authority.post(second_path + "cancel").status_code == 302
    other_count(first, 0)


def test_recheck_before_approval_decline_dismiss(app, dispatch):
    owner, authority, _, _ = dispatch.values()
    fields = profile_fields()
    owner.post("/volunteers/profile", data=fields)
    with app.app_context():
        vid = db.session.scalar(db.select(Volunteer.id).join(User).where(User.phone=="9876543210"))
    base = f"/volunteers/matches/report1/{vid}"
    del fields["is_available"]
    owner.post("/volunteers/profile", data=fields)
    open_report(app, "report1")
    assert authority.post(base+"/approve").status_code == 409
    owner.post("/volunteers/profile", data=profile_fields())
    assert authority.post(base+"/approve").status_code == 302
    with app.app_context():
        aid = db.session.scalar(db.select(VolunteerAssignment.id))
    assert owner.post(f"/volunteers/assignments/{aid}/decline").status_code == 302
    with app.app_context():
        assert db.session.get(VolunteerAssignment, aid).request.status == "verified"
    open_report(app, "report2")
    assert authority.post(base.replace("report1","report2")+"/dismiss").status_code == 302
    assert authority.post(base.replace("report1","report2")+"/approve").status_code == 409


def test_cancellation_with_browser_csrf_tokens(app, dispatch):
    owner, authority, donor, _ = dispatch.values()
    app.config["WTF_CSRF_ENABLED"] = True

    def token(client, page):
        response = client.get(page)
        assert response.status_code == 200
        return re.search(rb'name="csrf_token"[^>]*value="([^"]+)"', response.data)[1].decode()

    profile = "/volunteers/profile"
    matches = "/volunteers/matches/report1"
    assert owner.post(profile, data=profile_fields(csrf_token=token(owner, profile))).status_code == 302
    open_report(app, "report1")
    with app.app_context():
        vid = db.session.scalar(db.select(Volunteer.id).join(User).where(User.phone == "9876543210"))
    approve = f"{matches}/{vid}/approve"
    assert authority.post(approve, data={"csrf_token": token(owner, profile)}).status_code == 400
    assert donor.get(matches).status_code == 403
    assert authority.post(approve, data={"csrf_token": token(authority, matches)}).status_code == 302
    with app.app_context():
        aid = db.session.scalar(db.select(VolunteerAssignment.id))
    path = f"/volunteers/assignments/{aid}"
    assert owner.post(path + "/accept", data={"csrf_token": token(owner, "/volunteers/assignments")}).status_code == 302
    assert authority.post(path + "/cancel", data={"csrf_token": token(authority, matches)}).status_code == 302
    assert owner.get("/requests/report1").status_code == 404
    with app.app_context():
        assignment = db.session.get(VolunteerAssignment, aid)
        assert assignment.request.status == "verified"
        assert [event.status for event in assignment.events] == ["approved", "accepted", "cancelled"]
