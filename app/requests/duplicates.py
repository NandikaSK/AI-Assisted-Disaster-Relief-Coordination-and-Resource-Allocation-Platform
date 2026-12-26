"""Authority-only queue and single-decision review of suggested request pairs."""

from datetime import datetime, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from sqlalchemy.orm import joinedload
from wtforms import SelectField, TextAreaField
from wtforms.validators import Length

from app.extensions import db
from app.models import DuplicateFlag
from app.volunteers.services import lock_dispatch
from app.models.emergency_request import DUPLICATE_FLAG_STATUSES
from app.services.permissions import roles_required
from .services import REVIEWERS
from .removal import clean_removed_files, remove_confirmed_report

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
    if "flag_id" in request.args:
        flag_id = request.args.get("flag_id", type=int)
        if flag_id is None or not 1 <= flag_id <= 2**63 - 1:
            abort(400)
        query = query.where(DuplicateFlag.id == flag_id)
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
        remove_confirmed_report(flag, removed_by_id=current_user.id)
    db.session.commit()
    if form.decision.data == "confirmed":
        flash_removal(flag)
    else:
        flash("Match dismissed.", "success")
    return redirect(url_for("duplicates.queue", status=form.decision.data))


def flash_removal(flag):
    if clean_removed_files(flag):
        flash("Duplicate request and its assignments deleted.", "success")
    else:
        flash("Duplicate request deleted. Retry attachment cleanup in the Confirmed tab.", "warning")


@bp.post("/<int:flag_id>/remove")
@roles_required(*REVIEWERS)
def remove_previous(flag_id):
    lock_dispatch()
    flag = db.get_or_404(DuplicateFlag, flag_id)
    if flag.status != "confirmed":
        abort(409)
    if flag.request_id:
        remove_confirmed_report(flag, removed_by_id=current_user.id)
        db.session.commit()
    flash_removal(flag)
    return redirect(url_for("duplicates.queue", status="confirmed"))
