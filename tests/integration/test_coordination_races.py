"""Two independently authenticated reviewers act on the same fictional queue."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.extensions import db
from app.models import EmergencyRequest, Volunteer, VolunteerAssignment
from tests.integration.test_resources import users, request_emergency
from tests.integration.test_volunteers import profile_fields


def simultaneous(actions):
    gate = Barrier(len(actions))

    def run(action):
        gate.wait(timeout=15)
        return action().status_code

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return sorted(pool.map(run, actions))


def test_reviewers_cannot_consume_one_volunteer_slot_twice(app):
    sessions = users(app)
    codes = [request_emergency(app.test_client()) for _ in range(2)]
    assert sessions["volunteer"].post("/volunteers/profile", data=profile_fields()).status_code == 302
    with app.app_context():
        volunteer_id = db.session.scalar(db.select(Volunteer.id))

    def approve(role, code):
        return sessions[role].post(f"/volunteers/matches/{code}/{volunteer_id}/approve")

    assert simultaneous([lambda: approve("admin", codes[0]), lambda: approve("authority", codes[1])]) == [302, 409]
    with app.app_context():
        assert len(db.session.scalars(db.select(VolunteerAssignment)).all()) == 1


def test_parallel_reviews_record_one_state_transition(app):
    sessions = users(app)
    code = request_emergency(app.test_client())
    url = "/requests/" + code + "/status"

    def begin(role):
        return sessions[role].post(url, data={"status": "under_verification"})

    outcomes = simultaneous([lambda: begin("admin"), lambda: begin("authority")])
    assert outcomes[0] == 302 and outcomes[1] in (400, 409)
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest))
        assert [row.new_status for row in report.status_history] == ["submitted", "under_verification"]
