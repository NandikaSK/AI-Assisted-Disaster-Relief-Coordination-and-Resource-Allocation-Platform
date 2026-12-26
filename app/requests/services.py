"""Persist intake and history together, and scope queries to the signed-in user."""

from uuid import uuid4
from sqlalchemy import null

from app.extensions import db
from app.ml.priority_service import recommend
from app.ml.duplicate_service import flag_new_submission
from app.models import EmergencyRequest, RequestStatusHistory, Role, Volunteer, VolunteerAssignment
from app.models.emergency_request import STRUCTURED_FIELDS
from app.volunteers.matching import ACTIVE
from app.volunteers.services import dispatch_waiting, lock_dispatch, set_request_state
from .forms import NEEDS
from .images import save_photo
from .voice import save_voice

REVIEWERS = (Role.AUTHORITY, Role.ADMIN)
PARTICIPANTS = (Role.VOLUNTEER, *REVIEWERS)
NEXT_STATUS = {"submitted": "under_verification", "under_verification": "verified",
               "verified": "in_progress", "assigned": "in_progress", "in_progress": "completed"}
INTAKE_FIELDS = ("affected_person_name", "contact_number", "disaster_type", "description",
                 "district", "location_description", "accessibility", "latitude", "longitude", "people_affected",
                 "trapped_count", "children_count", "elderly_count", "other_vulnerable_count",
                 "has_medical_emergency", "reported_severity", "required_assistance")


def visible_requests(user):
    query = db.select(EmergencyRequest)
    if not user.has_role(*REVIEWERS):
        permitted = [EmergencyRequest.submitted_by_id == user.id, EmergencyRequest.affected_user_id == user.id]
        if user.has_role(Role.VOLUNTEER):
            permitted.append(db.select(VolunteerAssignment.id).join(Volunteer).where(
                VolunteerAssignment.request_id == EmergencyRequest.id, Volunteer.user_id == user.id,
                VolunteerAssignment.status.in_(ACTIVE)).exists())
        query = query.where(db.or_(*permitted))
    return query


def submit(form, user=None, *, voice_only=False):
    if voice_only:
        # Explicit SQL NULL prevents model defaults from inventing counts or negative indicators.
        report = EmergencyRequest(voice_only=True, latitude=form.latitude.data, longitude=form.longitude.data,
                                  **{field: null() for field in STRUCTURED_FIELDS})
    else:
        report = structured_report(form)
    report.request_code = uuid4().hex
    report.submitted_by_id = user.id if user else None
    report.status = "submitted"
    report.status_history.append(RequestStatusHistory(new_status="submitted", changed_by_id=report.submitted_by_id))
    path = None if voice_only else save_photo(form.image.data)
    voice = None
    try:
        voice = save_voice(form.voice.data)
        report.voice_filename = voice.name if voice else None
        report.image_filename = path.name if path else None
        lock_dispatch()
        db.session.add(report)
        if not voice_only:
            flag_new_submission(report)
            dispatch_waiting(report)
        db.session.commit()
    except Exception:
        db.session.rollback()
        if path:
            path.unlink(missing_ok=True)
        if voice:
            voice.unlink(missing_ok=True)
        raise
    return report


def structured_report(form):
    quantities = {key: form[key].data for key in NEEDS if form[key].data}
    report = EmergencyRequest(
        **{name: form[name].data for name in INTAKE_FIELDS},
        **{f"{key}_required": key in quantities for key in NEEDS},
        people_trapped=form.trapped_count.data > 0, assistance_quantities=quantities)
    report.recommended_priority, report.priority_source = recommend(report)
    return report


def advance(report, target, note, actor):
    """Compare and update the current status so concurrent reviews cannot both win."""
    previous = report.status
    lock_dispatch()
    if NEXT_STATUS.get(previous) != target:
        return False
    statement = db.update(EmergencyRequest).where(EmergencyRequest.id == report.id,
                                                  EmergencyRequest.status == previous,
                                                  EmergencyRequest.duplicate_of_id.is_(None))
    if target == "completed":
        statement = statement.where(~db.select(VolunteerAssignment.id).where(
            VolunteerAssignment.request_id == report.id, VolunteerAssignment.status.in_(ACTIVE)).exists())
    updated = db.session.execute(statement.values(status=target))
    if updated.rowcount != 1:
        db.session.rollback()
        return False
    db.session.add(RequestStatusHistory(request_id=report.id, previous_status=previous,
                                        new_status=target, note=note, changed_by_id=actor.id))
    if target == "verified":
        assignments = {item.status for item in report.volunteer_assignments}
        if assignments & {"in_progress", "completed"}:
            set_request_state(report, "in_progress", actor, "Volunteer work already started")
        elif assignments.intersection(ACTIVE):
            set_request_state(report, "assigned", actor, "Volunteer already dispatched")
    db.session.commit()
    return True
