"""Build authorized map layers on the server before sending them to the browser."""

from collections import Counter, defaultdict

from flask import Blueprint, abort, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import EmergencyRequest, Resource, Role, User, Volunteer
from app.models.emergency_request import PRIORITY_LEVELS, REQUEST_STATUSES
from app.requests.forms import DISTRICTS
from app.requests.services import REVIEWERS, visible_requests
from app.resources.forms import CATALOG
from app.resources.services import OPEN_STOCK
from app.services.permissions import roles_required
from app.volunteers.matching import MATCHABLE, ranked_matches

bp = Blueprint("location", __name__, url_prefix="/map")
LAYERS = {"request": "Emergency requests", "volunteer": "Volunteers", "centre": "Resource centres"}
ROLES = (*REVIEWERS, Role.VOLUNTEER, Role.NGO, Role.DONOR)


@bp.after_request
def private(response):
    response.cache_control.private = True
    response.cache_control.no_store = True
    # Tile requests may identify the application origin, never a private path or query.
    response.headers["Referrer-Policy"] = "strict-origin"
    return response


def point(record):
    if record.latitude is None or record.longitude is None:
        return None
    return (float(record.latitude), float(record.longitude))


def choice(key, allowed, default=""):
    value = request.args.get(key, default)
    if value and value not in allowed:
        abort(400, f"Invalid map filter: {key}.")
    return value


def request_entry(report, reviewer):
    priority = report.final_priority or (report.recommended_priority if reviewer else None)
    priority_label = (priority or "Unreviewed").title()
    if priority:
        priority_label += " (approved)" if report.final_priority else " (recommended)"
    return dict(kind="request", title=report.disaster_type or "Voice-only report",
                district=report.district or "Unspecified", point=point(report),
                summary=f"{report.status.replace('_', ' ').title()} · {priority_label}",
                critical=priority == "critical" and report.status in MATCHABLE,
                url=url_for("requests.detail", code=report.request_code))


def requests_layer(district, priority, status, reviewer):
    query = visible_requests(current_user).where(EmergencyRequest.duplicate_of_id.is_(None))
    if district:
        query = query.where(EmergencyRequest.district == district)
    if priority:
        level = (db.func.coalesce(EmergencyRequest.final_priority, EmergencyRequest.recommended_priority)
                 if reviewer else EmergencyRequest.final_priority)
        query = query.where(level == priority)
    if status == "open":
        query = query.where(EmergencyRequest.status.in_(MATCHABLE))
    elif status:
        query = query.where(EmergencyRequest.status == status)
    return [request_entry(report, reviewer) for report in db.session.scalars(query.order_by(EmergencyRequest.id))]


def volunteers_layer(district, reviewer):
    query = db.select(Volunteer).join(Volunteer.user).options(joinedload(Volunteer.user)).where(
        User.role == Role.VOLUNTEER, User.is_active.is_(True))
    if not reviewer:
        query = query.where(Volunteer.user_id == current_user.id)
    if district:
        query = query.where(Volunteer.district == district)
    return [dict(kind="volunteer", title=v.user.full_name if reviewer else "My volunteer location",
                 district=v.district or "Unspecified", point=point(v),
                 summary="Available" if v.is_available else "Unavailable")
            for v in db.session.scalars(query.order_by(Volunteer.id))]


def centres_layer(district, resource_type, reviewer):
    query = db.select(Resource).where(Resource.availability_status.in_(OPEN_STOCK), Resource.available_quantity > 0)
    if not reviewer:
        query = query.where(Resource.contributor_id == current_user.id)
    if district:
        query = query.where(Resource.district == district)
    if resource_type:
        query = query.where(Resource.resource_type == resource_type)
    sites = defaultdict(set)
    for lot in db.session.scalars(query.order_by(Resource.district, Resource.storage_location, Resource.id)):
        sites[lot.storage_location, lot.district, point(lot)].add(CATALOG[lot.resource_type][0])
    return [dict(kind="centre", title=name, district=area, point=coords, summary=", ".join(sorted(types)))
            for (name, area, coords), types in sites.items()]


@bp.get("/")
@roles_required(*ROLES)
def overview():
    reviewer = current_user.has_role(*REVIEWERS)
    if reviewer:
        layers = LAYERS
    elif current_user.has_role(Role.VOLUNTEER):
        layers = {k: LAYERS[k] for k in ("request", "volunteer")}
    else:
        layers = {"centre": LAYERS["centre"]}
    layer = choice("layer", layers)
    district = choice("district", DISTRICTS)
    priority = choice("priority", PRIORITY_LEVELS)
    status = choice("status", ("open", *REQUEST_STATUSES), "open")
    resource_type = choice("resource_type", CATALOG)
    enabled = {layer} if layer else set(layers)
    entries = []
    counts = defaultdict(Counter)
    if "request" in enabled:
        entries = requests_layer(district, priority, status, reviewer)
        for row in entries:
            tally = counts[row["district"]]
            tally["total"] += 1
            tally["critical"] += int(row["critical"])
            tally["mapped"] += int(row["point"] is not None)
    if "volunteer" in enabled:
        entries.extend(volunteers_layer(district, reviewer))
    if "centre" in enabled:
        entries.extend(centres_layer(district, resource_type, reviewer))
    return render_template("location/map.html", entries=entries, report=None, counts=counts,
        show_stats="request" in enabled, layers=layers, districts=DISTRICTS, priorities=PRIORITY_LEVELS,
        statuses=REQUEST_STATUSES, catalog=CATALOG, layer=layer, district=district, priority=priority,
        status=status, resource_type=resource_type)


@bp.get("/matches/<code>")
@roles_required(*REVIEWERS)
def matches(code):
    report = db.first_or_404(db.select(EmergencyRequest).filter_by(request_code=code, duplicate_of_id=None))
    entries = [request_entry(report, True)]
    for rank, match in enumerate(ranked_matches(report), 1):
        volunteer = match.volunteer
        distance = "Distance unknown" if match.distance is None else f"{match.distance:.1f} km straight-line distance"
        entries.append(dict(kind="volunteer", title=f"{rank}. {volunteer.user.full_name}", point=point(volunteer),
            district=volunteer.district or "Unspecified", summary=f"{match.score:g}/100 · {distance}"))
    return render_template("location/map.html", report=report, entries=entries, show_stats=False)
