"""Authority-only queue and single-decision review of suggested request pairs."""

from datetime import datetime, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from sqlalchemy.orm import joinedload
from wtforms import SelectField, TextAreaField
from wtforms.validators import Length

from app.extensions import db
from app.models import DuplicateFlag, EmergencyRequest
from app.models.assignment import AssignmentEvent
from app.volunteers.matching import ACTIVE
from app.volunteers.services import dispatch_waiting, lock_dispatch
from app.models.emergency_request import DUPLICATE_FLAG_STATUSES
from app.services.permissions import roles_required
from .services import REVIEWERS

bp = Blueprint("duplicates", __name__, url_prefix="/authority/duplicates")


class DecisionForm(FlaskForm):
    decision = SelectField(choices=["confirmed", "dismissed"])
    note = TextAreaField("Review note (optional)", validators=[Length(max=1000)])


@bp.get("/")
@roles_required(*REVIEWERS)
def queue():
    state = request.args.get("status", "pending")
    if state not in DUPLICATE_FLAG_STATUSES:
        abort(400)
    query = (db.select(DuplicateFlag).where(DuplicateFlag.status == state)
             .options(joinedload(DuplicateFlag.request), joinedload(DuplicateFlag.possible_duplicate),
                      joinedload(DuplicateFlag.reviewed_by))
             .order_by(DuplicateFlag.created_at.desc(), DuplicateFlag.id.desc()))
    page = db.paginate(query, per_page=15)
    return render_template("requests/duplicates.html", page=page, state=state,
                           states=DUPLICATE_FLAG_STATUSES, form=DecisionForm()), {
                               "Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"}


@bp.post("/<int:flag_id>/review")
@roles_required(*REVIEWERS)
def review(flag_id):
    form = DecisionForm()
    if not form.validate_on_submit():
        abort(400, "Choose a review decision and limit the note to 1000 characters.")
    lock_dispatch()
    flag = db.get_or_404(DuplicateFlag, flag_id)
    result = db.session.execute(db.update(DuplicateFlag).where(
        DuplicateFlag.id == flag_id, DuplicateFlag.status == "pending"
    ).values(status=form.decision.data, reviewed_by_id=current_user.id,
             reviewed_at=datetime.now(timezone.utc), review_note=(form.note.data or "").strip()))
    if result.rowcount != 1:
        db.session.rollback()
        abort(409, "This pair has already been reviewed.")
    if form.decision.data == "confirmed":
        newer, earlier = flag.request, flag.possible_duplicate
        if newer.duplicate_of_id or earlier.duplicate_of_id:
            abort(409, "This pair contains an archived request.")
        newer.duplicate_of_id = earlier.id
        # Flatten existing links when an earlier survivor is itself confirmed as a duplicate.
        db.session.execute(db.update(EmergencyRequest).where(EmergencyRequest.duplicate_of_id == newer.id)
                           .values(duplicate_of_id=earlier.id))
        for item in newer.volunteer_assignments:
            if item.status in ACTIVE:
                item.status = "cancelled"
                item.events.append(AssignmentEvent(actor_id=current_user.id, status="cancelled",
                                                   note="Request archived after duplicate review"))
        db.session.execute(db.update(DuplicateFlag).where(DuplicateFlag.status == "pending",
            db.or_(DuplicateFlag.request_id == newer.id, DuplicateFlag.possible_duplicate_id == newer.id))
            .values(status="dismissed", reviewed_by_id=current_user.id, reviewed_at=datetime.now(timezone.utc),
                    review_note="Closed because a report in this pair was archived."))
        dispatch_waiting(earlier)
        dispatch_waiting()
    db.session.commit()
    flash("Newer report archived." if form.decision.data == "confirmed" else "Match dismissed.", "success")
    return redirect(url_for("duplicates.queue", status=form.decision.data))
