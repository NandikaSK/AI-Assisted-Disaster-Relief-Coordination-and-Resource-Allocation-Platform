"""Role-scoped profile, dispatch and assignment pages."""

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import EmergencyRequest, Role, Volunteer, VolunteerAssignment
from app.requests.services import REVIEWERS
from app.services.permissions import roles_required
from .forms import ProfileForm, UpdateForm
from .matching import ACTIVE, MATCHABLE, SKILLS, ranked_matches, supported_categories
from .services import VOLUNTEER_ACTIONS, change_assignment, decide, dispatch_waiting, lock_dispatch

bp = Blueprint("volunteers", __name__, url_prefix="/volunteers")


@bp.after_request
def private(response):
    response.cache_control.no_store = True
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@bp.route("/profile", methods=["GET", "POST"])
@roles_required(Role.VOLUNTEER)
def profile():
    volunteer = current_user.volunteer_profile
    extras = [skill for skill in volunteer.skills if skill not in SKILLS.values()] if volunteer else []
    form = ProfileForm(obj=volunteer, data={"full_name": current_user.full_name, "phone": current_user.phone,
                                           "other_skills": "\n".join(extras)})
    if form.validate_on_submit():
        lock_dispatch()
        current_user.full_name = form.full_name.data
        current_user.phone = form.phone.data
        if volunteer is None:  # Accounts created before Phase 6
            volunteer = Volunteer(user_id=current_user.id)
            db.session.add(volunteer)
        volunteer.skills = list(dict.fromkeys([*form.skills.data, *form.additional_skills()]))
        for name in ("district", "location_description", "latitude", "longitude",
                     "experience_years", "is_available", "workload_limit", "vehicle_information",
                     "equipment", "assistance_categories"):
            setattr(volunteer, name, form[name].data)
        try:
            if volunteer.is_available:
                dispatch_waiting()
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            abort(409, "Could not save this profile. Check the contact number and reload.")
        flash("Volunteer profile saved.", "success")
        return redirect(url_for("volunteers.profile"))
    return render_template("volunteers/profile.html", form=form)


@bp.get("/assignments")
@roles_required(Role.VOLUNTEER)
def assignments():
    query = db.select(VolunteerAssignment).join(Volunteer).where(
        Volunteer.user_id == current_user.id, VolunteerAssignment.approved_at.is_not(None)
    ).order_by(VolunteerAssignment.updated_at.desc(), VolunteerAssignment.id.desc())
    profile = current_user.volunteer_profile
    ready = profile and profile.is_available and supported_categories(profile.skills, profile.assistance_categories)
    page = db.paginate(query, per_page=20)
    others = {}
    if page.items:
        # Only aggregate requests already visible on this volunteer's page.
        others = dict(db.session.execute(db.select(VolunteerAssignment.request_id, db.func.count())
            .where(VolunteerAssignment.request_id.in_([item.request_id for item in page.items]),
                   VolunteerAssignment.volunteer_id != profile.id,
                   VolunteerAssignment.status.in_(("accepted", "in_progress", "completed")))
            .group_by(VolunteerAssignment.request_id)).all())
    return render_template("volunteers/assignments.html", page=page, ready=ready, others=others,
                           actions=VOLUNTEER_ACTIONS, active=ACTIVE)


@bp.get("/matches/<code>")
@roles_required(*REVIEWERS)
def matches(code):
    report = db.first_or_404(db.select(EmergencyRequest).filter_by(request_code=code))
    needs = {key: skill for key, skill in SKILLS.items() if getattr(report, key + "_required")}
    return render_template("volunteers/matches.html", report=report, matches=ranked_matches(report), needs=needs,
                           matchable=report.duplicate_of_id is None and report.status in MATCHABLE, active=ACTIVE)


@bp.post("/matches/<code>/<int:volunteer_id>/<decision>")
@roles_required(*REVIEWERS)
def decision(code, volunteer_id, decision):
    if decision not in ("approve", "dismiss"):
        abort(404)
    decide(code, volunteer_id, decision, current_user)
    return redirect(url_for("volunteers.matches", code=code))


@bp.post("/assignments/<int:assignment_id>/<action>")
@roles_required(Role.VOLUNTEER, *REVIEWERS)
def update(assignment_id, action):
    form = UpdateForm()
    if not form.validate_on_submit():
        abort(400, "Keep the progress note within 1000 characters.")
    code = change_assignment(assignment_id, action, (form.note.data or "").strip(), current_user)
    if current_user.role == Role.VOLUNTEER:
        return redirect(url_for("volunteers.assignments"))
    return redirect(url_for("volunteers.matches", code=code))
