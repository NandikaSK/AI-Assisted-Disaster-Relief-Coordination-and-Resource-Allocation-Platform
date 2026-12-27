"""Private inbox and the failure receipt for the volunteer synchronization client."""

from datetime import datetime, timezone

from flask import Blueprint, abort, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models import EmergencyRequest, Notification, Resource, ResourceAllocation, Role, User, Volunteer, VolunteerAssignment
from app.models.user import LOGIN_ROLES
from app.requests.services import REVIEWERS, visible_requests
from app.services.notifications import notify
from app.services.permissions import roles_required
from app.volunteers.services import lock_record

bp = Blueprint("notifications", __name__, url_prefix="/notifications")
FAILURES = {"connection": "The connection was interrupted.", "validation": "The server could not validate the report.",
            "server": "The server could not confirm receipt.", "authentication": "Sign-in was required."}


def inbox_query():
    user = current_user
    query = db.select(Notification).where(Notification.recipient_id == user.id)
    if user.has_role(*REVIEWERS):
        return query.where(Notification.request_id.is_not(None))
    if user.has_role(Role.VOLUNTEER):
        reports = visible_requests(user).with_only_columns(EmergencyRequest.id)
        own_tasks = db.select(VolunteerAssignment.id).join(Volunteer).where(Volunteer.user_id == user.id)
        return query.where(Notification.notification_type != "new_request",
                           db.or_(Notification.notification_type.in_(("sync_failure","incident_duty")),
                                  Notification.assignment_id.in_(own_tasks), Notification.request_id.in_(reports)))
    stock = db.select(ResourceAllocation.id).join(Resource).where(Resource.contributor_id == user.id)
    return query.where(db.or_(Notification.notification_type == "incident_pledge",
        db.and_(Notification.notification_type == "resource_allocation", Notification.allocation_id.in_(stock))))


@bp.after_request
def private(response):
    response.cache_control.no_store = True
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@bp.get("/")
@roles_required(*LOGIN_ROLES)
def inbox():
    state = request.args.get("view", "all")
    if state not in ("all", "unread"):
        abort(400)
    query = inbox_query()
    if state == "unread":
        query = query.where(Notification.is_read.is_(False))
    page = db.paginate(query.options(selectinload(Notification.request).load_only(
        EmergencyRequest.request_code, EmergencyRequest.submitted_by_id)).order_by(
            Notification.created_at.desc(), Notification.id.desc()), per_page=25)
    return render_template("notifications.html", page=page, state=state)


@bp.post("/<int:item_id>/read")
@roles_required(*LOGIN_ROLES)
def mark_read(item_id):
    item = db.first_or_404(inbox_query().where(Notification.id == item_id))
    db.session.execute(db.update(Notification).where(Notification.id == item.id, Notification.is_read.is_(False))
                       .values(is_read=True, read_at=datetime.now(timezone.utc)))
    db.session.commit()
    return redirect(url_for("notifications.inbox"))


@bp.post("/sync-failures")
@roles_required(Role.VOLUNTEER)
def sync_failure():
    # The client can report a failed attempt once it can reach the server again.
    if "owner" in request.form and request.form["owner"] != f"user:{current_user.id}":
        abort(403)
    reason = request.form.get("reason", "")
    if reason not in FAILURES:
        abort(400, "Unknown synchronization failure.")
    message = f"Emergency report synchronization failed. {FAILURES[reason]} Check its synchronization status before retrying."
    lock_record(User, id=current_user.id)
    existing = db.session.scalar(db.select(Notification.id).filter_by(recipient_id=current_user.id,
        notification_type="sync_failure", message=message, is_read=False).limit(1))
    if existing is None:
        notify("sync_failure", message, recipients=[current_user.id])
        db.session.commit()
    return "", 204
