"""Persist intake and history together, and scope queries to the signed-in user."""

from uuid import uuid4

from app.extensions import db
from app.ml.priority_service import recommend
from app.ml.duplicate_service import flag_new_submission
from app.models import EmergencyRequest, RequestStatusHistory, Role
from .forms import NEEDS
from .images import save_photo

REVIEWERS = (Role.AUTHORITY, Role.ADMIN)
PARTICIPANTS = (Role.AFFECTED_PERSON, Role.VOLUNTEER, *REVIEWERS)
NEXT_STATUS = {"submitted": "under_verification", "under_verification": "verified",
               "verified": "in_progress", "in_progress": "completed"}
INTAKE_FIELDS = ("affected_person_name", "contact_number", "disaster_type", "description",
                 "district", "location_description", "accessibility", "latitude", "longitude", "people_affected",
                 "trapped_count", "children_count", "elderly_count", "other_vulnerable_count",
                 "has_medical_emergency", "reported_severity", "required_assistance")


def visible_requests(user):
    query = db.select(EmergencyRequest)
    if not user.has_role(*REVIEWERS):
        query = query.where(db.or_(EmergencyRequest.submitted_by_id == user.id,
                                   EmergencyRequest.affected_user_id == user.id))
    return query


def submit(form, user):
    quantities = {key: form[key].data for key in NEEDS if form[key].data}
    report = EmergencyRequest(
        **{name: form[name].data for name in INTAKE_FIELDS},
        **{f"{key}_required": key in quantities for key in NEEDS},
        request_code=uuid4().hex, submitted_by_id=user.id,
        affected_user_id=user.id if user.has_role(Role.AFFECTED_PERSON) else None,
        people_trapped=form.trapped_count.data > 0, assistance_quantities=quantities,
        status="submitted")
    report.status_history.append(RequestStatusHistory(new_status="submitted", changed_by_id=user.id))
    report.recommended_priority, report.priority_source = recommend(report)
    path = save_photo(form.image.data)
    try:
        report.image_filename = path.name if path else None
        db.session.add(report)
        flag_new_submission(report)
        db.session.commit()
    except Exception:
        db.session.rollback()
        if path:
            path.unlink(missing_ok=True)
        raise
    return report


def advance(report, target, note, actor):
    """Compare and update the current status so concurrent reviews cannot both win."""
    previous = report.status
    if NEXT_STATUS.get(previous) != target:
        return False
    updated = db.session.execute(db.update(EmergencyRequest).where(
        EmergencyRequest.id == report.id, EmergencyRequest.status == previous).values(status=target))
    if updated.rowcount != 1:
        db.session.rollback()
        return False
    db.session.add(RequestStatusHistory(request_id=report.id, previous_status=previous,
                                        new_status=target, note=note, changed_by_id=actor.id))
    db.session.commit()
    return True
