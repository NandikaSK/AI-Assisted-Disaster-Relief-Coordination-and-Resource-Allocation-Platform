"""Remove a confirmed duplicate while preserving the authority's review record."""

from pathlib import Path

from flask import abort, current_app

from app.extensions import db
from app.models import DuplicateFlag, EmergencyRequest, Notification, ResourceAllocation, VolunteerAssignment
from app.volunteers.services import dispatch_waiting
from app.resources.services import release_duplicate_stock


def remove_confirmed_report(flag, *, removed_by_id=None):
    """Caller holds the dispatch lock. The earlier report survives confirmation."""
    if flag.status != "confirmed" or not flag.request or not flag.possible_duplicate:
        abort(409, "This pair no longer has two reports to review.")
    report, original = flag.request, flag.possible_duplicate
    if report.id <= original.id:
        abort(409, "Check the report order before deleting a duplicate.")
    release_duplicate_stock(report, removed_by_id if removed_by_id is not None else flag.reviewed_by_id)
    flag.files_to_remove = [name for name in (report.image_filename, report.voice_filename) if name]
    related = db.session.scalars(db.select(DuplicateFlag).where(
        db.or_(DuplicateFlag.request_id == report.id, DuplicateFlag.possible_duplicate_id == report.id))).all()
    for pair in related:
        if pair.status == "pending":
            pair.status = "dismissed"
            pair.reviewed_by_id = flag.reviewed_by_id
            pair.reviewed_at = flag.reviewed_at
            pair.review_note = "Closed when a report in this pair was deleted as a confirmed duplicate."
        if pair.request_id == report.id:
            pair.removed_request_code = report.request_code
            pair.request = None
        if pair.possible_duplicate_id == report.id:
            pair.removed_earlier_code = report.request_code
            pair.possible_duplicate = None
    db.session.flush()
    db.session.execute(db.update(EmergencyRequest).where(EmergencyRequest.duplicate_of_id == report.id)
                       .values(duplicate_of_id=original.id))
    db.session.execute(db.delete(Notification).where(db.or_(
        Notification.request_id == report.id,
        Notification.assignment_id.in_(db.select(VolunteerAssignment.id).filter_by(request_id=report.id)),
        Notification.allocation_id.in_(db.select(ResourceAllocation.id).filter_by(request_id=report.id)))))
    db.session.delete(report)
    db.session.flush()
    dispatch_waiting(original)
    dispatch_waiting()


def clean_removed_files(flag):
    """Run after commit. Retain failed filenames for an idempotent retry."""
    directory = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    remaining = []
    for name in flag.files_to_remove or ():
        path = directory / name
        if path.parent.resolve() != directory or Path(name).name != name:
            raise ValueError("Unexpected attachment path")
        in_use = db.session.scalar(db.select(EmergencyRequest.id).where(db.or_(
            EmergencyRequest.image_filename == name, EmergencyRequest.voice_filename == name)).limit(1))
        if in_use is None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                current_app.logger.warning("Attachment cleanup pending for duplicate review %s", flag.id)
                remaining.append(name)
    flag.files_to_remove = remaining
    db.session.commit()
    return not remaining
