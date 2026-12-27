"""Controlled failures between a decision and its audit entry must roll back both."""
import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import EmergencyRequest, Resource, ResourceAllocation, Volunteer, VolunteerAssignment
from app.models.allocation import AllocationEvent
from app.models.assignment import AssignmentEvent
from tests.integration.test_resources import confirmation, request_emergency, stock_fields, users
from tests.integration.test_volunteers import profile_fields


@pytest.mark.parametrize("operation", ["assignment", "allocation"])
def test_interrupted_decision_can_be_retried(app, operation):
    sessions = users(app)
    authority = sessions["authority"]
    code = request_emergency(app.test_client())
    if operation == "allocation":
        assert sessions["ngo"].post("/resources/new", data=stock_fields()).status_code == 302
        with app.app_context():
            lot = db.session.scalar(db.select(Resource.resource_code))
        url, data = confirmation(authority.get("/resources/requests/"+code), lot)
        journal = AllocationEvent
    else:
        assert sessions["volunteer"].post("/volunteers/profile", data=profile_fields()).status_code == 302
        with app.app_context():
            vid = db.session.scalar(db.select(Volunteer.id))
        url, data = f"/volunteers/matches/{code}/{vid}/approve", {}
        journal = AssignmentEvent

    def fail(mapper, connection, target):
        raise RuntimeError("Fictional audit storage outage")

    event.listen(journal, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError, match="Fictional audit storage outage"):
            authority.post(url, data=data)
    finally:
        event.remove(journal, "before_insert", fail)
    with app.app_context():
        assert db.session.scalar(db.select(ResourceAllocation.id)) is None
        assert db.session.scalar(db.select(VolunteerAssignment.id)) is None
        if operation == "allocation":
            assert db.session.scalar(db.select(Resource.available_quantity)) == 10
    assert authority.post(url, data=data).status_code == 302
    with app.app_context():
        assert len(db.session.scalars(db.select(journal)).all()) == 1


def test_required_fields_and_invalid_foreign_key_roll_back(app):
    with app.app_context():
        db.session.add(EmergencyRequest(request_code="qa-invalid"))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
        assert db.session.scalar(db.select(EmergencyRequest.id)) is None
        db.session.add(EmergencyRequest(request_code="qa-invalid-link", voice_only=True, voice_filename="fixture.wav", incident_id=918273))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
        assert db.session.scalar(db.select(EmergencyRequest.id)) is None
