"""Incident map, reviewed assessments and relief coordination."""

import re
from datetime import timezone
from decimal import Decimal

from flask import (
    Blueprint,
    abort,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user
from sqlalchemy.orm import load_only

from app.extensions import db
from app.models import EmergencyRequest, Notification, Resource, ResourceAllocation
from app.models.incident import DisasterIncident as Incident
from app.models.incident import (
    IncidentDuty,
    IncidentNeed,
    IncidentPledge,
    IncidentUpdate,
    now,
)
from app.requests.forms import DISTRICTS
from app.requests.services import REVIEWERS
from app.resources.forms import CATALOG, SPECIFIC
from app.resources.services import (
    OPEN_STOCK,
    commit_stock,
    committed_quantities,
    confirm,
    deliver_allocation,
    open_report,
    requirements,
    validate_unit,
)
from app.services.permissions import roles_required
from app.volunteers.matching import ACTIVE, GEAR, SKILLS, proximity_points
from app.volunteers.services import VOLUNTEER_ACTIONS, lock_dispatch

from .forms import (
    IMPACT,
    STAFF,
    ImpactForm,
    IncidentForm,
    StaffingForm,
    SupplyForm,
)
from .summary import available_workers, summaries

bp = Blueprint("incidents", __name__, url_prefix="/incidents")


def reviewer():
    return current_user.is_authenticated and current_user.has_role(*REVIEWERS)


def visible():
    query = db.select(Incident)
    return query if reviewer() else query.where(Incident.verified.is_(True))


def get_incident(iid):
    return db.first_or_404(visible().where(Incident.id == iid))


def log(incident, message, **values):
    incident.updated_at = now()
    db.session.add(
        IncidentUpdate(incident_id=incident.id, actor_id=current_user.id, message=message, **values)
    )


def finish(incident):
    db.session.commit()
    return redirect(url_for("incidents.detail", iid=incident.id))


def check_open(incident):
    if incident.status == "resolved":
        abort(409, "This incident is resolved.")


def need_for(incident, nid, kind):
    return db.first_or_404(db.select(IncidentNeed).filter_by(id=nid, incident_id=incident.id, kind=kind))


def dashboard_data():
    incidents = db.session.scalars(
        visible()
        .options(
            load_only(
                Incident.name,
                Incident.district,
                Incident.location,
                Incident.disaster_type,
                Incident.severity,
                Incident.status,
                Incident.verified,
                Incident.source,
                Incident.updated_at,
                Incident.latitude,
                Incident.longitude,
            )
        )
        .order_by(Incident.updated_at.desc(), Incident.id.desc())
    ).all()
    measures = summaries([i.id for i in incidents])
    records = []
    for i in incidents:
        stats = measures[i.id]
        precision = 6 if reviewer() else 2
        records.append(
            dict(
                id=i.id,
                name=i.name,
                district=i.district,
                location=i.location,
                type=i.disaster_type,
                severity=i.severity,
                status=i.status,
                verified=i.verified,
                source=i.source,
                updated=i.updated_at.isoformat(),
                point=None
                if i.latitude is None
                else [round(float(i.latitude), precision), round(float(i.longitude), precision)],
                shortage=any(row.remaining for row in stats["supplies"]),
                staffing=any(row["remaining"] for row in stats["staff"]),
                href=url_for("incidents.detail", iid=i.id),
            )
        )
    return records


def monitor_context():
    unread = 0
    if current_user.is_authenticated:
        from app.routes.notifications import inbox_query

        unread = db.session.scalar(
            inbox_query()
            .where(Notification.is_read.is_(False))
            .with_only_columns(db.func.count(Notification.id))
        )
    updates = db.select(
        Incident.id, Incident.name, IncidentUpdate.message, IncidentUpdate.created_at
    ).join(IncidentUpdate, IncidentUpdate.incident_id == Incident.id)
    if not reviewer():
        updates = updates.where(Incident.verified.is_(True))
    recent_updates = db.session.execute(updates.order_by(IncidentUpdate.id.desc()).limit(5)).all()
    return dict(
        records=dashboard_data(),
        districts=DISTRICTS,
        reviewer=reviewer(),
        unread=unread,
        incident_updates=recent_updates,
    )


@bp.get("/")
def monitor():
    return render_template("incidents/monitor.html", **monitor_context())


@bp.get("/feed")
def feed():
    return jsonify(records=dashboard_data(), checked_at=now().isoformat())


@bp.route("/new", methods=["GET", "POST"])
@bp.route("/<int:iid>/edit", methods=["GET", "POST"])
@roles_required(*REVIEWERS)
def edit(iid=None):
    if request.method == "POST":
        lock_dispatch()
    incident = get_incident(iid) if iid else Incident()
    revision = incident.updated_at.isoformat() if iid else None
    if iid and request.method == "POST" and request.form.get("revision") != revision:
        abort(409, "This incident has changed. Reopen it and review the latest information before saving.")
    form = IncidentForm(obj=incident if iid else None)
    if form.validate_on_submit():
        for field in (
            "name",
            "district",
            "location",
            "disaster_type",
            "description",
            "situation",
            "accessibility",
            "severity",
            "source",
            "latitude",
            "longitude",
            "status",
        ):
            setattr(incident, field, form[field].data)
        incident.reported_at = form.reported_at.data.replace(tzinfo=timezone.utc)
        incident.authority_id = current_user.id
        if not iid:
            db.session.add(incident)
            db.session.flush()
        log(incident, "Incident updated" if iid else "Incident created")
        return finish(incident)
    return render_template(
        "incidents/form.html", form=form, revision=revision, title="Edit incident" if iid else "Create incident"
    ), (400 if request.method == "POST" else 200)


@bp.post("/<int:iid>/verify")
@roles_required(*REVIEWERS)
def verify(iid):
    lock_dispatch()
    incident = get_incident(iid)
    if not incident.verified:
        incident.verified, incident.verified_by_id, incident.verified_at = True, current_user.id, now()
        log(incident, "Incident verified for publication")
    return finish(incident)


@bp.route("/<int:iid>/impact", methods=["GET", "POST"])
@roles_required(*REVIEWERS)
def impact(iid):
    if request.method == "POST":
        lock_dispatch()
    incident = get_incident(iid)
    latest = db.session.scalar(
        db.select(IncidentUpdate)
        .filter_by(incident_id=iid)
        .where(IncidentUpdate.impact.is_not(None))
        .order_by(IncidentUpdate.id.desc())
        .limit(1)
    )
    form = ImpactForm(data=latest.impact if latest else {})
    if form.validate_on_submit():
        if form.fatalities.data is not None and form.confidence.data != "verified":
            form.fatalities.errors.append("Fatalities require a verified assessment.")
        elif request.form.get("previous", "0") != str(latest.id if latest else 0):
            abort(409, "A newer assessment exists. Reload before recording a correction.")
        else:
            log(
                incident,
                "Human impact assessment recorded",
                impact={k: form[k].data for k in IMPACT},
                confidence=form.confidence.data,
                source=form.source.data,
            )
            return finish(incident)
    return render_template(
        "incidents/form.html",
        form=form,
        title="Human impact assessment",
        previous=latest.id if latest else 0,
    ), (400 if request.method == "POST" else 200)


@bp.post("/<int:iid>/requests")
@roles_required(*REVIEWERS)
def associate(iid):
    lock_dispatch()
    incident = get_incident(iid)
    report = db.first_or_404(
        db.select(EmergencyRequest).filter_by(request_code=request.form.get("code", ""))
    )
    action = request.form.get("action")
    if action == "unlink" and report.incident_id == iid:
        linked_commitments = (
            db.select(IncidentPledge.id)
            .join(IncidentNeed)
            .where(
                IncidentNeed.request_code == report.request_code,
                IncidentPledge.status.in_(("pledged", "allocated")),
            )
            .limit(1)
        )
        if db.session.scalar(linked_commitments):
            abort(409, "Resolve the request contributions before unlinking.")
        report.incident_id = None
    elif action == "link" and report.incident_id in (None, iid):
        report.incident_id = iid
    else:
        abort(409, "Review the existing incident link before changing it.")
    log(incident, "Emergency request linked" if action == "link" else "Emergency request unlinked")
    return finish(incident)


@bp.route("/<int:iid>/needs/<kind>", methods=["GET", "POST"])
@roles_required(*REVIEWERS)
def needs(iid, kind):
    if request.method == "POST":
        lock_dispatch()
    incident = get_incident(iid)
    check_open(incident)
    if kind not in ("supply", "staff"):
        abort(404)
    form = SupplyForm() if kind == "supply" else StaffingForm()
    if form.validate_on_submit():
        category = form.category.data
        spec = (
            " ".join(form.specification.data.casefold().split())
            if kind == "supply" and category in SPECIFIC
            else ""
        )
        if kind == "supply":
            validate_unit(category, form.quantity.data)
            if category in SPECIFIC and not spec:
                abort(400, "Specify the item or pack size.")
        n = db.session.scalar(
            db.select(IncidentNeed).filter_by(
                incident_id=iid, kind=kind, category=category, specification=spec, request_code=""
            )
        )
        if n is None:
            n = IncidentNeed(incident_id=iid, kind=kind, category=category, specification=spec)
            db.session.add(n)
        elif kind == "supply":
            assigned = (
                db.session.scalar(
                    db.select(db.func.sum(IncidentPledge.quantity)).where(
                        IncidentPledge.need_id == n.id,
                        IncidentPledge.status.in_(("allocated", "delivered")),
                    )
                )
                or 0
            )
            if form.quantity.data < assigned:
                abort(409, "The target is below the committed quantity.")
        elif form.quantity.data < db.session.scalar(
            db.select(db.func.count(IncidentDuty.id)).where(
                IncidentDuty.need_id == n.id, IncidentDuty.status.in_(ACTIVE)
            )
        ):
            abort(409, "The target is below the assigned headcount.")
        n.quantity, n.urgency = form.quantity.data, form.urgency.data
        log(
            incident,
            "Resource requirement updated" if kind == "supply" else "Volunteer requirement updated",
        )
        return finish(incident)
    return render_template(
        "incidents/form.html",
        form=form,
        title="Resource requirement" if kind == "supply" else "Volunteer requirement",
    ), (400 if request.method == "POST" else 200)


@bp.post("/<int:iid>/request-supplies/<code>/pledge")
@bp.post("/<int:iid>/needs/<int:nid>/pledge")
@roles_required("donor", "ngo")
def pledge(iid, nid=None, code=None):
    lock_dispatch()
    incident = get_incident(iid)
    key = request.form.get("key", "")
    if not re.fullmatch("[0-9a-f]{32}", key):
        abort(400)
    stock = db.first_or_404(
        db.select(Resource).filter_by(
            resource_code=request.form.get("stock", ""), contributor_id=current_user.id
        )
    )
    if code:
        report = db.first_or_404(
            db.select(EmergencyRequest).filter_by(request_code=code, incident_id=iid)
        )
        kind, spec = stock.resource_type, stock.specification
        demand = requirements(report).get((kind, spec), 0)
        if not open_report(report) or not demand:
            abort(409, "This request has no outstanding compatible requirement.")
        n = db.session.scalar(
            db.select(IncidentNeed).filter_by(
                incident_id=iid, request_code=code, category=kind, specification=spec, kind="supply"
            )
        )
        if n is None:
            n = IncidentNeed(
                incident_id=iid,
                request_code=code,
                category=kind,
                specification=spec,
                kind="supply",
                quantity=0,
                urgency=report.final_priority or "unknown",
            )
            db.session.add(n)
            db.session.flush()
    else:
        n = need_for(incident, nid, "supply")
        if n.request_code:
            abort(409)
        demand = n.quantity
    raw = request.form.get("quantity", "")
    if not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", raw):
        abort(400)
    qty = Decimal(raw)
    previous = db.session.scalar(db.select(IncidentPledge).filter_by(submission_key=key))
    if previous:
        if (previous.need_id, previous.owner_id, previous.stock_id, previous.quantity) != (
            n.id,
            current_user.id,
            stock.id,
            qty,
        ):
            abort(409)
        return finish(incident)
    check_open(incident)
    validate_unit(n.category, qty)
    if (
        (stock.resource_type, stock.specification, stock.unit)
        != (n.category, n.specification, CATALOG[n.category][1])
        or stock.availability_status not in OPEN_STOCK
        or not 0 < qty <= min(stock.available_quantity, demand)
    ):
        abort(409, "Check the stock lot, unit and available quantity.")
    db.session.add(
        IncidentPledge(
            need_id=n.id, stock_id=stock.id, quantity=qty, owner_id=current_user.id, submission_key=key
        )
    )
    log(incident, "Contribution pledged")
    return finish(incident)


@bp.post("/<int:iid>/pledges/<int:pid>/<action>")
@roles_required(*REVIEWERS)
def review_pledge(iid, pid, action):
    lock_dispatch()
    incident = get_incident(iid)
    p = db.first_or_404(
        db.select(IncidentPledge)
        .join(IncidentNeed)
        .where(IncidentPledge.id == pid, IncidentNeed.incident_id == iid)
    )
    if action == "approve" and p.status == "pledged":
        check_open(incident)
        stock = p.stock
        if p.need.request_code:
            report = db.first_or_404(
                db.select(EmergencyRequest).filter_by(request_code=p.need.request_code, incident_id=iid)
            )
            item = (stock.resource_type, stock.specification)
            remaining = requirements(report).get(item, 0) - committed_quantities(report).get(item, 0)
            fields = dict(
                quantity=p.quantity,
                operation_key=p.submission_key,
                expected_version=stock.version,
                expected_remaining=remaining,
            )
            confirm(report, stock, current_user, **fields)
            db.session.flush()
            p.allocation_id = db.session.scalar(
                db.select(ResourceAllocation.id).filter_by(request_id=report.id, resource_id=stock.id)
            )
        else:
            committed = (
                db.session.scalar(
                    db.select(db.func.sum(IncidentPledge.quantity)).where(
                        IncidentPledge.need_id == p.need_id,
                        IncidentPledge.status.in_(("allocated", "delivered")),
                    )
                )
                or 0
            )
            if p.quantity > p.need.quantity - committed:
                abort(409, "Outstanding need has changed.")
            commit_stock(stock, p.quantity)
        p.status = "allocated"
    elif action == "deliver" and p.status == "allocated":
        if p.allocation_id:
            deliver_allocation(db.session.get(ResourceAllocation, p.allocation_id), current_user)
        p.status = "delivered"
    elif action == "decline" and p.status == "pledged":
        p.status = "declined"
    else:
        abort(409)
    log(incident, f"Contribution #{p.id} {p.status}: {p.quantity} {p.stock.unit} of {CATALOG[p.need.category][0].lower()}")
    db.session.add(
        Notification(
            recipient_id=p.owner_id,
            notification_type="incident_pledge",
            message=f"Contribution {p.id} for incident {iid}: {p.status}.",
        )
    )
    return finish(incident)


def fit(incident, category, worker, occupied):
    """Rank eligible opt-ins with the same distance, availability and workload weights as request matching."""
    v = worker
    weights = current_app.config["MATCH_WEIGHTS"]
    _, near = proximity_points(incident, v)
    gear = set(v.equipment)
    if v.vehicle_information:
        gear.add("Transport vehicle")
    equipment = {skill: GEAR[key] for key, skill in SKILLS.items()}
    equipment.update({"Transportation": "Transport vehicle", "Medical professional": "First aid kit"})
    gear_match = equipment.get(STAFF[category]) in gear
    return round(
        weights["skills"]
        + weights["availability"]
        + near * weights["distance"]
        + weights["equipment"] * gear_match
        + weights["workload"] * (1 - occupied / v.workload_limit),
        1,
    )


@bp.post("/<int:iid>/needs/<int:nid>/interest")
@roles_required("volunteer")
def interest(iid, nid):
    lock_dispatch()
    incident = get_incident(iid)
    check_open(incident)
    need = need_for(incident, nid, "staff")
    worker = current_user.volunteer_profile
    if not worker or not any(
        v.id == worker.id and STAFF[need.category] in v.skills for v, _ in available_workers()
    ):
        abort(409, "This opportunity requires a matching skill and spare capacity.")
    if not db.session.scalar(db.select(IncidentDuty.id).filter_by(need_id=nid, volunteer_id=worker.id)):
        db.session.add(IncidentDuty(need_id=nid, volunteer_id=worker.id))
        log(incident, "Volunteer interest received")
    return finish(incident)


@bp.post("/<int:iid>/duties/<int:did>/<action>")
@roles_required("volunteer", *REVIEWERS)
def duty(iid, did, action):
    lock_dispatch()
    incident = get_incident(iid)
    d = db.first_or_404(
        db.select(IncidentDuty)
        .join(IncidentNeed)
        .where(IncidentDuty.id == did, IncidentNeed.incident_id == iid)
    )
    if reviewer():
        if d.status == "interested" and action == "approve":
            check_open(incident)
            occupied = db.session.scalar(
                db.select(db.func.count(IncidentDuty.id)).where(
                    IncidentDuty.need_id == d.need_id, IncidentDuty.status.in_(ACTIVE)
                )
            )
            if occupied >= d.need.quantity or not any(
                v.id == d.volunteer_id and STAFF[d.need.category] in v.skills
                for v, _ in available_workers()
            ):
                abort(409, "Capacity or eligibility changed.")
            if d.need.category in ("Trained rescue personnel", "Medical professionals"):
                evidence = request.form.get("qualification", "").strip()
                if not 5 <= len(evidence) <= 180:
                    abort(400, "Record the checked professional qualification.")
                d.qualification_evidence = evidence
            d.status, d.approved_by_id = "approved", current_user.id
        elif action == "cancel" and d.status in ("interested", *ACTIVE):
            d.status = "cancelled"
        else:
            abort(409)
        db.session.add(
            Notification(
                recipient_id=d.volunteer.user_id,
                notification_type="incident_duty",
                message=f"Incident {iid}: your {d.need.category} duty is {d.status}.",
            )
        )
    else:
        if d.volunteer.user_id != current_user.id:
            abort(404)
        target = VOLUNTEER_ACTIONS.get(d.status, {}).get(action)
        if not target or action == "update":
            abort(409)
        d.status = target
    log(incident, "Volunteer duty " + d.status.replace("_", " "))
    return finish(incident)
