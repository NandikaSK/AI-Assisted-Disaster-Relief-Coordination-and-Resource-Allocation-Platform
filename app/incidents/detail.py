"""Incident detail projections and private work lists."""

from uuid import uuid4

from flask import render_template
from flask_login import current_user
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import DuplicateFlag, Resource, Volunteer
from app.models import EmergencyRequest as Report
from app.models.incident import (
    DisasterIncident,
    IncidentDuty,
    IncidentNeed,
    IncidentPledge,
    IncidentUpdate,
)
from app.resources.forms import CATALOG
from app.resources.services import OPEN_STOCK
from app.services.permissions import roles_required
from app.volunteers.matching import ACTIVE

from .forms import IMPACT, STAFF
from .routes import bp, fit, get_incident, reviewer
from .summary import available_workers, summaries


@bp.get("/<int:iid>")
def detail(iid):
    incident = get_incident(iid)
    stats = summaries([iid])[iid]
    admin = reviewer()
    role = current_user.role if current_user.is_authenticated else "guest"
    updates = db.session.scalars(
        db.select(IncidentUpdate).filter_by(incident_id=iid).order_by(IncidentUpdate.id.desc()).limit(15)
    ).all()
    assessments = db.session.scalars(
        db.select(IncidentUpdate)
        .filter_by(incident_id=iid)
        .where(IncidentUpdate.impact.is_not(None))
        .order_by(IncidentUpdate.id.desc())
    ).all()
    links, related = [], []
    if admin:
        links = db.session.execute(
            db.select(Report.request_code, Report.status).filter_by(incident_id=iid)
        ).all()
        linked = db.select(Report.id).filter_by(incident_id=iid)
        related = db.session.scalars(
            db.select(DuplicateFlag)
            .where(
                DuplicateFlag.status == "pending",
                db.or_(
                    DuplicateFlag.request_id.in_(linked), DuplicateFlag.possible_duplicate_id.in_(linked)
                ),
            )
            .options(
                joinedload(DuplicateFlag.request).load_only(Report.request_code),
                joinedload(DuplicateFlag.possible_duplicate).load_only(Report.request_code),
            )
        ).all()
    stock, pledges, duties = [], [], []
    if role in ("ngo", "donor"):
        stock = db.session.scalars(
            db.select(Resource)
            .filter_by(contributor_id=current_user.id)
            .where(Resource.available_quantity > 0, Resource.availability_status.in_(OPEN_STOCK))
        ).all()
    if admin or role in ("ngo", "donor"):
        q = (
            db.select(IncidentPledge)
            .join(IncidentNeed)
            .filter(IncidentNeed.incident_id == iid)
            .options(joinedload(IncidentPledge.need), joinedload(IncidentPledge.stock))
        )
        if not admin:
            q = q.where(IncidentPledge.owner_id == current_user.id)
        pledges = db.session.scalars(q.order_by(IncidentPledge.id.desc())).all()
    eligible = {}
    worker = current_user.volunteer_profile if role == "volunteer" else None
    if admin or worker:
        workers = available_workers()
        eligible = {v.id: (v, load) for v, load in workers}
        q = (
            db.select(IncidentDuty)
            .join(IncidentNeed)
            .where(IncidentNeed.incident_id == iid)
            .options(
                joinedload(IncidentDuty.need),
                joinedload(IncidentDuty.volunteer).joinedload(Volunteer.user),
            )
        )
        if not admin:
            q = q.where(IncidentDuty.volunteer_id == worker.id)
        duties = db.session.scalars(q.order_by(IncidentDuty.id)).all()
    ranks = {
        d.id: fit(incident, d.need.category, *eligible[d.volunteer_id])
        for d in duties
        if d.volunteer_id in eligible and STAFF[d.need.category] in eligible[d.volunteer_id][0].skills
    }
    duties = sorted(duties, key=lambda d: -ranks.get(d.id, -1))
    return render_template(
        "incidents/detail.html",
        i=incident,
        s=stats,
        admin=admin,
        role=role,
        updates=updates,
        assessments=assessments,
        impact_labels=IMPACT,
        links=links,
        related=related,
        catalog=CATALOG,
        stock=stock,
        pledges=pledges,
        duties=duties,
        ranks=ranks,
        active=ACTIVE,
        worker=worker,
        eligible=worker and worker.id in eligible,
        interest_ids={d.need_id for d in duties},
        new_key=lambda: uuid4().hex,
    )


@bp.get("/my-work")
@roles_required("volunteer", "ngo", "donor")
def my_work():
    if current_user.role == "volunteer":
        rows = db.session.execute(
            db.select(
                DisasterIncident, IncidentNeed.category, IncidentDuty.status, IncidentDuty.updated_at
            )
            .join(IncidentNeed, IncidentNeed.incident_id == DisasterIncident.id)
            .join(IncidentDuty)
            .join(Volunteer)
            .where(Volunteer.user_id == current_user.id)
            .order_by(IncidentDuty.updated_at.desc())
        ).all()
    else:
        rows = db.session.execute(
            db.select(
                DisasterIncident, IncidentNeed.category, IncidentPledge.status, IncidentPledge.updated_at
            )
            .join(IncidentNeed, IncidentNeed.incident_id == DisasterIncident.id)
            .join(IncidentPledge)
            .where(IncidentPledge.owner_id == current_user.id)
            .order_by(IncidentPledge.updated_at.desc())
        ).all()
    return render_template("incidents/work.html", rows=rows, catalog=CATALOG)
