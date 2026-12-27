"""Serialize dispatch decisions and record their history atomically."""

from datetime import datetime, timezone

from flask import abort
from sqlalchemy import text

from app.extensions import db
from app.models import EmergencyRequest, Volunteer, VolunteerAssignment
from app.models.assignment import AssignmentEvent
from app.requests.lifecycle import has_allocated_resources, set_request_state
from app.services.notifications import notify
from .matching import ACTIVE, MATCHABLE, ranked_matches

VOLUNTEER_ACTIONS = {"approved": {"accept": "accepted", "decline": "declined"},
                     "accepted": {"start": "in_progress"},
                     "in_progress": {"update": "in_progress", "finish": "completed"}}


def lock_record(model, **filters):
    # A no-op UPDATE takes a row lock on PostgreSQL and a writer lock on SQLite.
    result = db.session.execute(db.update(model).filter_by(**filters)
                                .values(updated_at=model.updated_at))
    if result.rowcount != 1:
        abort(404)


def lock_dispatch():
    """Serialize decisions that change availability, request eligibility or workload."""
    if db.engine.dialect.name == "postgresql":
        db.session.execute(text("SELECT pg_advisory_xact_lock(174593, 6)"))
    else:
        db.session.execute(text("UPDATE volunteers SET id=id WHERE 1=0"))


def assignment_notice(assignment, message):
    notify("assignment_acceptance" if assignment.status == "accepted" else "volunteer_assignment",
           message, report=assignment.request, assignment=assignment, reviewers=True,
           recipients=[assignment.volunteer.user_id, assignment.request.submitted_by_id])


def record_decision(report, match, approved, actor, evidence=""):
    assignment = VolunteerAssignment(request=report, volunteer=match.volunteer,
                    recommendation_score=match.score, recommendation_reasons=match.reasons,
                    status="approved" if approved else "cancelled",
                    approved_by_id=actor.id if approved and actor else None,
                    approved_at=datetime.now(timezone.utc) if approved else None)
    db.session.add(assignment)
    note = "Assignment approved" if approved else "Recommendation dismissed"
    if evidence:
        note += ". Qualification checked: " + evidence
    assignment.events.append(AssignmentEvent(actor_id=actor.id if actor else None, status=assignment.status, note=note))
    if approved:
        assignment_notice(assignment, "A volunteer assignment is ready for response.")
    if approved and report.status == "verified":
        set_request_state(report, "assigned", actor, "Volunteer assignment approved")


def decide(code, volunteer_id, decision, actor, evidence=""):
    lock_dispatch()
    lock_record(EmergencyRequest, request_code=code)
    report = db.session.scalar(db.select(EmergencyRequest).filter_by(request_code=code))
    matches = ranked_matches(report, volunteer_id)
    if not matches:
        abort(409, "This match is no longer available. Refresh the recommendations.")
    if decision == "approve" and report.rescue_required:
        if "Rescue support" not in matches[0].volunteer.skills or not 5 <= len(evidence) <= 180:
            abort(400, "Verify rescue training and record the qualification reference before approval.")
    record_decision(report, matches[0], decision == "approve", actor, evidence[:180])
    db.session.commit()


def change_assignment(assignment_id, action, note, actor):
    lock_dispatch()
    query = db.select(VolunteerAssignment.request_id).where(VolunteerAssignment.id == assignment_id)
    if actor.role == "volunteer":
        query = query.join(Volunteer).where(Volunteer.user_id == actor.id)
    request_id = db.session.scalar(query)
    if request_id is None:
        abort(404)
    lock_record(EmergencyRequest, id=request_id)
    assignment = db.session.get(VolunteerAssignment, assignment_id)
    if actor.role in ("authority", "admin") and action == "verify":
        if assignment.approved_by_id is not None or assignment.status not in (*ACTIVE, "completed"):
            abort(409, "This assignment cannot be verified.")
        if assignment.request.rescue_required and ("Rescue support" not in assignment.volunteer.skills or len(note)<5):
            abort(400,"Verify rescue training and enter a qualification reference.")
        assignment.approved_by_id = actor.id
        assignment.approved_at = datetime.now(timezone.utc)
        assignment.events.append(AssignmentEvent(actor_id=actor.id, status=assignment.status,
                                                  note="Legacy assignment verified" + (": " + note if note else "")))
        notify("volunteer_assignment", "An authority verified the volunteer assignment.", report=assignment.request,
               assignment=assignment, recipients=[assignment.volunteer.user_id])
        db.session.commit()
        return assignment.request.request_code
    if actor.role == "volunteer":
        if action in ("accept","start") and assignment.approved_by_id is None:
            abort(409,"An authority must first review this legacy offer.")
        target = VOLUNTEER_ACTIONS.get(assignment.status, {}).get(action)
    else:
        target = "cancelled" if action == "cancel" and assignment.status in ACTIVE else None
    if not target:
        abort(409, "This action is unavailable for the current assignment.")
    if action == "update" and not note:
        abort(400, "Enter a progress note.")
    assignment.status = target
    if note:
        assignment.progress_note = note
    if target == "accepted":
        assignment.accepted_at = datetime.now(timezone.utc)
    if target == "completed":
        assignment.completed_at = datetime.now(timezone.utc)
    assignment.events.append(AssignmentEvent(actor_id=actor.id, status=target, note=note))
    assignment_notice(assignment, "Volunteer progress updated." if action == "update" else
                      f"Volunteer assignment {target.replace('_', ' ')}.")
    report = assignment.request
    if action == "start" and report.status in ("assigned", "verified"):
        if report.status == "verified":
            set_request_state(report, "assigned", actor, "Existing volunteer assignment recorded.")
        set_request_state(report, "in_progress", actor, "Approved volunteer started work")
    if target in ("declined", "cancelled") and report.status == "assigned":
        remaining = db.session.scalar(db.select(VolunteerAssignment.id).where(
            VolunteerAssignment.request_id == request_id, VolunteerAssignment.status.in_(ACTIVE)).limit(1))
        if remaining is None and not has_allocated_resources(report):
            set_request_state(report, "verified", actor, "No active volunteer assignments remain")
    db.session.commit()
    return report.request_code
