"""Protected dashboard routes for each platform role."""

from __future__ import annotations

from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user

from app.models.user import Role
from app.extensions import db
from app.models import EmergencyRequest
from app.services.permissions import roles_required


dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


ROLE_DASHBOARDS = {
    Role.AFFECTED_PERSON.value: "dashboard.affected_person",
    Role.VOLUNTEER.value: "dashboard.volunteer",
    Role.NGO.value: "dashboard.ngo",
    Role.DONOR.value: "dashboard.donor",
    Role.AUTHORITY.value: "dashboard.authority",
    Role.ADMIN.value: "dashboard.authority",
}


def _render_dashboard(title: str, description: str):
    return render_template("dashboard/role_dashboard.html", title=title, description=description)


@dashboard_bp.get("/")
@roles_required(*ROLE_DASHBOARDS)
def index():
    """Redirect an authenticated user to only their own dashboard."""
    return redirect(url_for(ROLE_DASHBOARDS[current_user.role]))


@dashboard_bp.get("/affected-person")
@roles_required(Role.AFFECTED_PERSON)
def affected_person():
    return _render_dashboard("Affected Person Dashboard", "Track your submitted emergency requests securely.")


@dashboard_bp.get("/volunteer")
@roles_required(Role.VOLUNTEER)
def volunteer():
    return _render_dashboard("Volunteer Dashboard", "Manage your availability and assigned relief operations.")


@dashboard_bp.get("/ngo")
@roles_required(Role.NGO)
def ngo():
    return _render_dashboard("NGO Dashboard", "Manage organizational relief resources and allocations.")


@dashboard_bp.get("/donor")
@roles_required(Role.DONOR)
def donor():
    return _render_dashboard("Donor Dashboard", "View your contribution records and relief impact.")


@dashboard_bp.get("/authority")
@roles_required(Role.AUTHORITY, Role.ADMIN)
def authority():
    recent = db.session.scalars(db.select(EmergencyRequest).where(EmergencyRequest.duplicate_of_id.is_(None)).order_by(
        EmergencyRequest.submitted_at.desc(), EmergencyRequest.id.desc()).limit(10)).all()
    response = render_template("dashboard/role_dashboard.html", title="Authority Dashboard",
                               description="Review emergency requests and approve their priority.", recent=recent)
    return response, {"Cache-Control": "private, no-store"}
