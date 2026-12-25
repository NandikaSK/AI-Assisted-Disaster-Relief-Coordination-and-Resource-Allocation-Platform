"""Authenticated intake, tracking, and authority review."""

from datetime import datetime, timezone

from flask import Blueprint, abort, current_app, flash, redirect, render_template, send_from_directory, url_for
from flask_login import current_user

from app.extensions import db
from app.models import EmergencyRequest
from app.models.emergency_request import PriorityReview
from app.services.permissions import roles_required
from app.volunteers.matching import MATCHABLE
from .forms import NEEDS, PriorityForm, RequestForm, ReviewForm
from .images import InvalidPhoto
from .voice import InvalidVoice
from .services import NEXT_STATUS, PARTICIPANTS, REVIEWERS, advance, submit, visible_requests

bp = Blueprint("requests", __name__, url_prefix="/requests")


@bp.after_request
def private_response(response):
    response.cache_control.no_store = True
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def find_report(code):
    query = visible_requests(current_user).where(EmergencyRequest.request_code == code)
    return db.first_or_404(query)


@bp.get("/")
@roles_required(*PARTICIPANTS)
def index():
    query = visible_requests(current_user).order_by(EmergencyRequest.submitted_at.desc(), EmergencyRequest.id.desc())
    if current_user.has_role(*REVIEWERS):
        query = query.where(EmergencyRequest.duplicate_of_id.is_(None))
    page = db.paginate(query, per_page=25)
    return render_template("requests/index.html", page=page)


@bp.route("/new", methods=["GET", "POST"])
@roles_required(*PARTICIPANTS)
def new():
    defaults = {}
    if current_user.role == "affected_person":
        defaults = {"affected_person_name": current_user.full_name, "contact_number": current_user.phone}
    form = RequestForm(data=defaults)
    if form.validate_on_submit():
        try:
            report = submit(form, current_user)
        except InvalidPhoto as exc:
            form.image.errors.append(str(exc))
        except InvalidVoice as exc:
            form.voice.errors.append(str(exc))
        else:
            flash("Your request has been received.", "success")
            return redirect(url_for("requests.detail", code=report.request_code))
    return render_template("requests/new.html", form=form)


def review_form(report):
    form = ReviewForm()
    target = NEXT_STATUS.get(report.status)
    form.status.choices = [target] if target else []
    return form


@bp.get("/<code>")
@roles_required(*PARTICIPANTS)
def detail(code):
    report = find_report(code)
    return render_template("requests/detail.html", report=report, needs=NEEDS,
                           matchable=report.duplicate_of_id is None and report.status in MATCHABLE,
                           priority_form=PriorityForm() if current_user.has_role(*REVIEWERS) else None,
                           review=review_form(report) if current_user.has_role(*REVIEWERS) else None)


@bp.post("/<code>/priority")
@roles_required(*REVIEWERS)
def approve_priority(code):
    report = find_report(code)
    if report.duplicate_of_id:
        abort(409, "This duplicate is archived.")
    form = PriorityForm()
    if not form.validate_on_submit():
        abort(400, "Choose a valid priority.")
    report.final_priority = form.final_priority.data
    report.priority_overridden_by_id = current_user.id
    report.priority_reviewed_at = datetime.now(timezone.utc)
    db.session.add(PriorityReview(request_id=report.id, reviewer_id=current_user.id,
                                  priority=report.final_priority, reviewed_at=report.priority_reviewed_at))
    db.session.commit()
    flash("Approved priority saved.", "success")
    return redirect(url_for("requests.detail", code=code))


@bp.post("/<code>/status")
@roles_required(*REVIEWERS)
def status(code):
    report = find_report(code)
    form = review_form(report)
    if not form.validate_on_submit():
        abort(400, "Invalid status or update. Reload the request and try again.")
    if not advance(report, form.status.data, form.note.data, current_user):
        abort(409, "Reload the request and resolve any active volunteer assignments before completion.")
    return redirect(url_for("requests.detail", code=code))


@bp.get("/<code>/photo")
@roles_required(*PARTICIPANTS)
def photo(code):
    report = find_report(code)
    if not report.image_filename:
        abort(404)
    response = send_from_directory(current_app.config["UPLOAD_FOLDER"], report.image_filename,
                                   mimetype="image/jpeg", download_name="request-photo.jpg")
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.get("/<code>/voice")
@roles_required(*PARTICIPANTS)
def voice(code):
    report = find_report(code)
    if not report.voice_filename:
        abort(404)
    response = send_from_directory(current_app.config["UPLOAD_FOLDER"], report.voice_filename,
                                   mimetype="audio/wav", download_name="voice-message.wav")
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
