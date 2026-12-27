"""Persist intake and history together, and scope queries to the signed-in user."""

from uuid import uuid4
from sqlalchemy import null

from app.extensions import db
from app.ml.priority_service import recommend
from app.ml.duplicate_service import flag_new_submission
from app.models import EmergencyRequest, RequestStatusHistory, Role, Volunteer, VolunteerAssignment
from app.models.emergency_request import STRUCTURED_FIELDS
from app.models.assignment import AssignmentEvent
from app.resources.services import release_confirmed_stock
from app.services.notifications import notify
from app.volunteers.matching import ACTIVE
from app.volunteers.services import assignment_notice, dispatch_waiting, lock_dispatch
from .lifecycle import has_allocated_resources, set_request_state
from .forms import NEEDS
from .images import save_photo
from .voice import save_voice

REVIEWERS = (Role.AUTHORITY, Role.ADMIN)
PARTICIPANTS = (Role.VOLUNTEER, *REVIEWERS)
NEXT_STATUS = {"submitted": ("under_verification",), "priority_assigned": ("under_verification",),
               "under_verification": ("verified", "rejected"), "assigned": ("in_progress",),
               "in_progress": ("completed",)}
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


def submit(form, user=None, *, voice_only=False, sync_receipt=None):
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
        if sync_receipt is not None:
            report.client_request_id = sync_receipt.client_id
            sync_receipt.request = report
            db.session.add(sync_receipt)
        notify("new_request", "A new emergency request needs review.", report=report, reviewers=True)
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


def next_states(report):
    if report.status == "verified":
        # Support requests whose assignments predate lifecycle integration.
        handled = any(a.status in (*ACTIVE, "completed") for a in report.volunteer_assignments)
        return ("assigned",) if handled or has_allocated_resources(report) else ()
    return NEXT_STATUS.get(report.status, ())


def advance(report, target, note, actor):
    """Apply an authority decision. The caller locks before reading the report."""
    if report.duplicate_of_id or target not in next_states(report):
        return False
    if target in ("verified", "rejected") and not (note or "").strip():
        return False
    if target == "completed" and any(a.status in ACTIVE for a in report.volunteer_assignments):
        return False
    set_request_state(report, target, actor, note)
    if target == "rejected":
        for assignment in report.volunteer_assignments:
            if assignment.status in ACTIVE:
                assignment.status = "cancelled"
                assignment.events.append(AssignmentEvent(actor_id=actor.id, status="cancelled",
                    note="Request rejected during verification."))
                assignment_notice(assignment, "Your assignment was cancelled following request review.")
        release_confirmed_stock(report, actor.id)
        dispatch_waiting()
    if target == "verified":
        assignments = {item.status for item in report.volunteer_assignments}
        if assignments.intersection((*ACTIVE, "completed")) or has_allocated_resources(report):
            set_request_state(report, "assigned", actor, "Existing volunteer or resource assignment recorded.")
        if assignments & {"in_progress", "completed"}:
            set_request_state(report, "in_progress", actor, "Volunteer work already started")
    db.session.commit()
    return True
