"""Exercise the dashboard through its protected HTTP endpoint with committed records."""

from datetime import datetime, timezone
from uuid import uuid4

from flask import template_rendered

from app.extensions import db
from app.models import (DuplicateFlag, EmergencyRequest, RequestStatusHistory, Resource, ResourceAllocation,
                        User, Volunteer, VolunteerAssignment)
from app.models.allocation import AllocationEvent, ResourceNeed
from app.models.assignment import AssignmentEvent


def seed_operations():
    authority = User(full_name="Coordinator", role="authority", email="office@example.com", phone="9870000123")
    authority.set_password("DashboardTest123")
    person = User(full_name="Volunteer", role="volunteer", email="helper@example.com", phone="9870000456")
    person.set_password("DashboardTest123")
    helper = Volunteer(user=person, district="Idukki", is_available=True, workload_limit=2)
    db.session.add_all([authority, helper])
    reports = []
    for code, district, status, priority in (
        ("case-a", "Idukki", "submitted", "critical"), ("case-b", "Idukki", "verified", "high"),
        ("case-c", "Wayanad", "completed", "low"), ("case-d", None, "under_verification", None)):
        r = EmergencyRequest(request_code=code, voice_only=True, voice_filename="private.wav",
                             district=district, status=status, recommended_priority=priority)
        db.session.add(r)
        reports.append(r)
    first, second, closed, unspecified = reports
    first.final_priority = "medium"
    first.latitude, first.longitude = 9.85, 76.98
    first.assistance_quantities = {"food": 100, "water": 4}
    second.assistance_quantities = {"food": 6}
    closed.assistance_quantities = {"food": 900}
    db.session.flush()
    db.session.add(ResourceNeed(request_id=first.id, resource_type="food", specification="",
                                quantity=5, updated_by_id=authority.id))
    for r, state in ((first, "accepted"), (second, "approved"), (closed, "completed"),
                     (unspecified, "declined")):
        assignment = VolunteerAssignment(request=r, volunteer=helper, status=state)
        assignment.events.append(AssignmentEvent(status=state))
        db.session.add(assignment)
    db.session.add(RequestStatusHistory(request=second, new_status="verified"))
    db.session.add(DuplicateFlag(request=first, possible_duplicate=unspecified, similarity_score=0.85))
    food = Resource(resource_code="food", district="Wayanad", storage_location="A", resource_type="food",
                    quantity=8, available_quantity=5, unit="meals", contributor=authority,
                    availability_status="low_stock")
    water = Resource(resource_code="water", district="Idukki", storage_location="B", resource_type="drinking_water",
                     quantity=10, available_quantity=10, unit="litres", contributor=authority)
    db.session.add_all([food, water])
    db.session.add(ResourceAllocation(request=first, resource=food, requested_quantity=5, allocated_quantity=3,
                                      status="confirmed"))
    db.session.add(AllocationEvent(resource=food, request_code=first.request_code, actor_id=authority.id,
                   quantity=3, balance_after=5, operation_key=uuid4().hex, action="confirmed",
                   created_at=datetime.now(timezone.utc)))
    db.session.commit()


def dashboard_context(client, app, path):
    seen = []
    def capture(sender, template, context, **extra):
        seen.append(context)
    with template_rendered.connected_to(capture, app):
        response = client.get(path)
    assert response.status_code == 200
    assert response.cache_control.no_store
    return response, seen[0]


def test_live_measures_filters_and_queues(client, app):
    path = "/dashboard/authority"
    with app.app_context():
        seed_operations()
    client.post("/auth/login", data={"email": "office@example.com", "password": "DashboardTest123"})
    response, data = dashboard_context(client, app, path)
    assert data["emergency"] == {"Total requests": 4, "Pending verification": 2, "Verified": 1, "Completed": 1}
    assert data["charts"]["priority"] == {"Critical": 0, "High": 1, "Medium": 1, "Low": 1, "Unassigned": 1}
    assert data["charts"]["district"] == {"Idukki": 2, "Wayanad": 1, "Unspecified": 1}
    assert data["volunteers"] == {"Total volunteers": 1, "Available volunteers": 0,
                                  "Assigned volunteers": 1, "Active assignments": 2}
    assert data["resources"] == {"Available stock lots": 2, "Allocated stock lots": 1,
                                 "Low-stock lots": 1, "Resource shortages": 1}
    assert data["shortages"] == [("Food", "", 3, "meals")]
    queues = {label: {r.request_code for r in rows} for label, _, rows in data["queues"]}
    assert queues == {"Awaiting verification": {"case-a", "case-d"}, "Awaiting volunteer assignment": {"case-d"},
                      "Awaiting resource allocation": {"case-a", "case-b"}, "Ongoing relief activities": {"case-a", "case-b"}}
    assert len(data["pairs"]) == 1 and len(data["entries"]) == 1
    pair_url = f"/authority/duplicates/?flag_id={data['pairs'][0].id}"
    assert pair_url.encode() in response.data and b"case-d" in client.get(pair_url).data
    assert {e.kind for e in data["activity"]} >= {"Request", "Resource allocation", "Volunteer assignment"}
    assert b"private.wav" not in response.data and b"/resources/requests/case-b" in response.data
    _, scoped = dashboard_context(client, app, path + "?district=Idukki&status=submitted&priority=medium")
    assert scoped["emergency"]["Total requests"] == 1 and scoped["volunteers"]["Active assignments"] == 1
    assert scoped["resources"]["Available stock lots"] == 1 and not scoped["shortages"]
    assert {e.code for e in scoped["activity"]} == {"case-a"}
    assert len(scoped["pairs"]) == 1
    with app.app_context():
        db.session.scalar(db.select(DuplicateFlag)).status = "dismissed"
        db.session.scalar(db.select(VolunteerAssignment).filter_by(status="accepted")).status = "cancelled"
        db.session.commit()
    _, updated = dashboard_context(client, app, path)
    assert not updated["pairs"] and updated["volunteers"]["Available volunteers"] == 1
    _, empty = dashboard_context(client, app, path + "?district=Kollam")
    assert not empty["entries"] and not empty["activity"] and not empty["pairs"]
    assert client.get(path + "?status=unknown").status_code == 400
