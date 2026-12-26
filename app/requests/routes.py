"""Authenticated intake, tracking, and authority review."""

from datetime import datetime, timezone

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user
from itsdangerous import BadData, URLSafeSerializer

from app.extensions import db
from app.models import EmergencyRequest, RequestStatusHistory
from app.models.emergency_request import PriorityReview
from app.services.permissions import roles_required
from app.services.notifications import notify
from app.volunteers.matching import MATCHABLE
from app.volunteers.services import dispatch_waiting, lock_dispatch
from .forms import NEEDS, PriorityForm, RequestForm, ReviewForm, VoiceNeedsForm, VoiceReportForm
from .images import InvalidPhoto
from .voice import InvalidVoice
from .services import PARTICIPANTS, REVIEWERS, advance, next_states, submit, visible_requests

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
def new():
    user = current_user if current_user.is_authenticated else None
    if user and not user.has_role(*PARTICIPANTS):
        abort(403)
    voice_only = request.args.get("mode") == "voice"
    form = VoiceReportForm() if voice_only else RequestForm()
    if form.validate_on_submit():
        try:
            report = submit(form, user, voice_only=voice_only)
        except InvalidPhoto as exc:
            form.image.errors.append(str(exc))
        except InvalidVoice as exc:
            form.voice.errors.append(str(exc))
        else:
            if user is None:
                token = receipt_signer().dumps(report.request_code)
                return redirect(url_for("requests.receipt", token=token))
            flash("Your request has been received.", "success")
            return redirect(url_for("requests.detail", code=report.request_code))
    return render_template("requests/new.html", form=form, voice_only=voice_only)


def receipt_signer():
    return URLSafeSerializer(current_app.secret_key, salt="public-emergency-receipt-v1")


@bp.get("/receipt/<token>")
def receipt(token):
    try:
        code = receipt_signer().loads(token)
    except BadData:
        abort(404)
    report = db.first_or_404(db.select(EmergencyRequest).filter_by(request_code=code))
    return render_template("requests/receipt.html", report=report)


def review_form(report):
    form = ReviewForm()
    form.status.choices = list(next_states(report))
    return form


@bp.get("/<code>")
@roles_required(*PARTICIPANTS)
def detail(code):
    report = find_report(code)
    may_share = current_user.has_role(*REVIEWERS) or current_user.id == report.submitted_by_id
    return render_template("requests/detail.html", report=report, needs=NEEDS,
                           receipt_token=receipt_signer().dumps(code) if may_share else None,
                           selected_needs=[key for key in NEEDS if getattr(report, key + "_required")],
                           matchable=report.duplicate_of_id is None and report.status in MATCHABLE,
                           priority_form=PriorityForm() if current_user.has_role(*REVIEWERS) else None,
                           review=review_form(report) if current_user.has_role(*REVIEWERS) else None)


@bp.post("/<code>/voice-needs")
@roles_required(*REVIEWERS)
def voice_needs(code):
    form = VoiceNeedsForm()
    if not form.validate_on_submit():
        abort(400, "Choose an assistance category from the recording.")
    lock_dispatch()
    report = find_report(code)
    if (not report.voice_only or report.duplicate_of_id or report.status not in MATCHABLE or
            any(getattr(report, key + "_required") for key in NEEDS)):
        abort(409, "Reload the report to see its current dispatch details.")
    categories = sorted(set(form.categories.data))
    for key in categories:
        setattr(report, key + "_required", True)
    report.status_history.append(RequestStatusHistory(previous_status=report.status, new_status=report.status,
        changed_by_id=current_user.id, note="Assistance identified from recording: " + ", ".join(categories)))
    dispatch_waiting(report)
    db.session.commit()
    flash("Assistance recorded. Matching has checked for available volunteers.", "success")
    return redirect(url_for("requests.detail", code=code))


@bp.post("/<code>/priority")
@roles_required(*REVIEWERS)
def approve_priority(code):
    lock_dispatch()
    report = find_report(code)
    if report.duplicate_of_id:
        abort(409, "This duplicate is archived.")
    form = PriorityForm()
    if not form.validate_on_submit():
        abort(400, "Choose a valid priority.")
    changed = report.final_priority != form.final_priority.data
    report.final_priority = form.final_priority.data
    report.priority_overridden_by_id = current_user.id
    report.priority_reviewed_at = datetime.now(timezone.utc)
    db.session.add(PriorityReview(request_id=report.id, reviewer_id=current_user.id,
                                  priority=report.final_priority, reviewed_at=report.priority_reviewed_at))
    if changed:
        notify("priority_change", f"Approved priority is now {report.final_priority}.", report=report,
               participants=True, reviewers=True)
    db.session.commit()
    flash("Approved priority saved.", "success")
    return redirect(url_for("requests.detail", code=code))


@bp.post("/<code>/status")
@roles_required(*REVIEWERS)
def status(code):
    lock_dispatch()
    report = find_report(code)
    form = review_form(report)
    if not form.validate_on_submit():
        abort(400, next(iter(form.note.errors), "Invalid status or update. Reload the request and try again."))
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
