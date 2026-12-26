"""Stage recipient-specific alerts in the same transaction as their source event."""

from app.extensions import db
from app.models import Notification, Role, User, Volunteer, VolunteerAssignment
from app.volunteers.matching import ACTIVE


def notify(kind, message, *, report=None, assignment=None, allocation=None,
           reviewers=False, participants=False, recipients=()):
    ids = {user_id for user_id in recipients if user_id is not None}
    if reviewers:
        ids.update(db.session.scalars(db.select(User.id).where(
            User.role.in_((Role.AUTHORITY, Role.ADMIN)), User.is_active.is_(True))))
    if participants:
        if report.submitted_by_id:
            ids.add(report.submitted_by_id)
        ids.update(db.session.scalars(db.select(Volunteer.user_id).join(VolunteerAssignment)
            .where(VolunteerAssignment.request_id == report.id, VolunteerAssignment.status.in_(ACTIVE))))
    for recipient_id in ids:
        db.session.add(Notification(recipient_id=recipient_id, notification_type=kind, message=message,
                                    request=report, assignment=assignment, allocation=allocation))
