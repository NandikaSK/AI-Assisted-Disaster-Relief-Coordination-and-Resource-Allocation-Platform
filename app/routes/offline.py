"""A session-free intake shell and a CSRF-protected synchronization boundary."""

import hashlib
import json
from uuid import UUID

from flask import Blueprint, current_app, jsonify, render_template, request, url_for
from flask_login import current_user
from flask_wtf.csrf import generate_csrf
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models import SyncReceipt
from app.requests.forms import RequestForm, VoiceReportForm
from app.requests.images import InvalidPhoto
from app.requests.routes import receipt_signer
from app.requests.services import PARTICIPANTS, submit
from app.requests.voice import InvalidVoice
from app.volunteers.services import lock_dispatch

bp = Blueprint("offline", __name__)


def principal():
    if not current_user.is_authenticated:
        return "guest"
    return f"user:{current_user.id}" if current_user.has_role(*PARTICIPANTS) else "restricted"


@bp.get("/service-worker.js")
def worker():
    response = current_app.send_static_file("service-worker.js")
    response.cache_control.no_cache = True
    return response


@bp.get("/offline/")
def shell():
    # This cached HTML must never render a user, private values or CSRF tokens.
    voice = request.args.get("mode") == "voice"
    form = (VoiceReportForm if voice else RequestForm)(formdata=None, meta={"csrf": False})
    return render_template("requests/new.html", form=form, voice_only=voice, offline_shell=True)


@bp.get("/offline/session")
def session_info():
    return jsonify(owner=principal(), role=current_user.role if current_user.is_authenticated else "guest",
                   csrf=generate_csrf()), {"Cache-Control": "private, no-store"}


def fingerprint(form, owner, mode):
    fields = {}
    for field in form:
        if field.name == "csrf_token":
            continue
        value = field.data
        if isinstance(value, FileStorage):
            value.stream.seek(0)
            digest = hashlib.file_digest(value.stream, "sha256").hexdigest()
            value.stream.seek(0)
            value = {"content": digest}
        fields[field.name] = value
    canonical = json.dumps([owner, mode, fields], sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


@bp.post("/offline/submissions")
def synchronize():
    owner = principal()
    if owner == "restricted" or request.form.get("owner") != owner:
        return jsonify(error="Return to the original reporting account to synchronize."), 403
    key = request.form.get("client_id", "")
    try:
        parsed = UUID(key)
    except ValueError:
        parsed = None
    mode = request.form.get("mode")
    if not parsed or parsed.version != 4 or str(parsed) != key or mode not in ("written", "voice"):
        return jsonify(error="Invalid local request identifier or report format."), 400
    voice = mode == "voice"
    form = VoiceReportForm() if voice else RequestForm()
    if not form.validate_on_submit():
        return jsonify(errors=form.errors), 422
    digest = fingerprint(form, owner, mode)
    # Same transaction lock as intake, dispatch and deletion on both database backends.
    lock_dispatch()
    receipt = db.session.get(SyncReceipt, key)
    if receipt:
        if receipt.payload_digest != digest:
            return jsonify(error="This identifier is already associated with another submission."), 409
        report = receipt.request
        if report is None:
            return jsonify(error="The server previously received this report. Its record has since been removed."), 410
        status = 200
    else:
        try:
            report = submit(form, current_user if current_user.is_authenticated else None, voice_only=voice,
                            sync_receipt=SyncReceipt(client_id=key, payload_digest=digest))
        except (InvalidPhoto, InvalidVoice) as exc:
            return jsonify(errors={"image" if isinstance(exc, InvalidPhoto) else "voice": [str(exc)]}), 422
        status = 201
    link = (url_for("requests.receipt", token=receipt_signer().dumps(report.request_code)) if owner == "guest"
            else url_for("requests.detail", code=report.request_code))
    return jsonify(client_id=key, request_code=report.request_code, location=link), status, {
        "Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"}
