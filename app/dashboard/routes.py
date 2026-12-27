"""Protected dashboard routes for each platform role."""

from __future__ import annotations

from flask import Blueprint, abort, redirect, render_template, request, url_for
from flask_login import current_user

from app.models.user import Role
from app.models.emergency_request import PRIORITY_LEVELS, REQUEST_STATUSES
from app.requests.forms import DISTRICTS
from app.services.permissions import roles_required
from .overview import overview
from app.incidents.routes import monitor_context


dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


ROLE_DASHBOARDS = {
    Role.VOLUNTEER.value: "dashboard.volunteer",
    Role.NGO.value: "dashboard.ngo",
    Role.DONOR.value: "dashboard.donor",
    Role.AUTHORITY.value: "dashboard.authority",
    Role.ADMIN.value: "dashboard.authority",
}


def _render_dashboard(title: str, description: str):
    return render_template("dashboard/role_dashboard.html", title=title, description=description, **monitor_context())


@dashboard_bp.get("/")
@roles_required(*ROLE_DASHBOARDS)
def index():
    """Redirect an authenticated user to only their own dashboard."""
    return redirect(url_for(ROLE_DASHBOARDS[current_user.role]))


@dashboard_bp.get("/affected-person")
def affected_person():
    return redirect(url_for("requests.new"))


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
    options = {"district": DISTRICTS, "priority": PRIORITY_LEVELS, "status": REQUEST_STATUSES}
    filters = {name: request.args.get(name, "") for name in options}
    for name, value in filters.items():
        if value and value not in options[name]:
            abort(400, f"Invalid {name} filter.")
    return render_template("dashboard/authority.html", options=options, filters=filters,
                           **monitor_context(), **overview(**filters)), {"Cache-Control": "private, no-store", "Referrer-Policy": "strict-origin"}
