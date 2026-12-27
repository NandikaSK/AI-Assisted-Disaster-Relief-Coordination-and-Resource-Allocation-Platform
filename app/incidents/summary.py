"""Build incident measures at their original grain before combining them."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import load_only

from app.extensions import db
from app.models import EmergencyRequest as Report
from app.models import (
    Resource,
    ResourceAllocation,
    User,
    Volunteer,
    VolunteerAssignment,
)
from app.models.allocation import COMMITTED, ResourceNeed
from app.models.incident import IncidentDuty, IncidentNeed, IncidentPledge
from app.resources.services import intake_requirements
from app.volunteers.matching import ACTIVE, active_workload

from .forms import STAFF


@dataclass
class Supply:
    category: str
    specification: str
    urgency: str
    updated_at: object
    need_id: int | None = None
    request_code: str = ""
    required: Decimal = Decimal(0)
    pledged: Decimal = Decimal(0)
    allocated: Decimal = Decimal(0)
    delivered: Decimal = Decimal(0)

    @property
    def remaining(self):
        return max(0, self.required - self.allocated - self.delivered)

    @property
    def percent(self):
        if not self.required:
            return 0
        if self.delivered >= self.required:
            return 100
        return min(99, round(100 * self.delivered / self.required))


def available_workers(*, skills_only=False):
    occupied = active_workload()
    query = (
        db.select(Volunteer, occupied)
        .join(Volunteer.user)
        .where(
            User.is_active.is_(True),
            User.role == "volunteer",
            Volunteer.is_available.is_(True),
            occupied < Volunteer.workload_limit,
        )
    )
    if skills_only:
        query = query.options(load_only(Volunteer.id, Volunteer.skills))
    return db.session.execute(query).all()


def summaries(ids):
    """Bulk projections exclude reporter contacts, media and residential coordinates."""
    results = {i: dict(stages=Counter(), supplies=[], staff=[], assigned_ids=set()) for i in ids}
    if not results:
        return results
    supply_by_request = {}
    reports = db.session.execute(
        db.select(
            Report.id,
            Report.request_code,
            Report.incident_id,
            Report.status,
            Report.assistance_quantities,
            Report.updated_at,
            Report.final_priority,
        ).where(Report.incident_id.in_(ids), Report.duplicate_of_id.is_(None))
    ).all()
    for r in reports:
        results[r.incident_id]["stages"][r.status] += 1
        if r.status == "rejected":
            continue
        for (kind, spec), qty in intake_requirements(r).items():
            supply_by_request[r.id, kind, spec] = Supply(
                kind, spec, r.final_priority or "unknown", r.updated_at, required=qty
            )
    for need in db.session.scalars(
        db.select(ResourceNeed)
        .join(Report)
        .where(Report.incident_id.in_(ids), Report.status != "rejected", Report.duplicate_of_id.is_(None))
    ):
        supply_by_request[need.request_id, need.resource_type, need.specification] = Supply(
            need.resource_type, need.specification, "unknown", need.updated_at, required=need.quantity
        )
    rows = db.session.execute(
        db.select(
            ResourceAllocation.request_id,
            Resource.resource_type,
            Resource.specification,
            ResourceAllocation.status,
            ResourceAllocation.allocated_quantity,
            ResourceAllocation.updated_at,
        )
        .join(Resource, Resource.id == ResourceAllocation.resource_id)
        .join(Report, Report.id == ResourceAllocation.request_id)
        .where(Report.incident_id.in_(ids), ResourceAllocation.status.in_(COMMITTED))
    )
    for rid, kind, spec, status, qty, stamp in rows:
        row = supply_by_request.get((rid, kind, spec))
        if row:
            if status == "fulfilled":
                row.delivered += qty
            else:
                row.allocated += qty
            row.updated_at = max(row.updated_at, stamp)
    linked_rows = {}
    report_index = {r.id: r for r in reports}
    for (rid, kind, spec), row in supply_by_request.items():
        row.urgency = report_index[rid].final_priority or "unknown"
        row.request_code = report_index[rid].request_code
        linked_rows[row.request_code, kind, spec] = row
        results[report_index[rid].incident_id]["supplies"].append(row)
    assigned = db.session.execute(
        db.select(Report.incident_id, VolunteerAssignment.volunteer_id)
        .join(VolunteerAssignment, VolunteerAssignment.request_id == Report.id)
        .where(Report.incident_id.in_(ids), VolunteerAssignment.status.in_(ACTIVE))
        .distinct()
    )
    for incident_id, vid in assigned:
        results[incident_id]["assigned_ids"].add(vid)
    needs = db.session.scalars(
        db.select(IncidentNeed).where(IncidentNeed.incident_id.in_(ids)).order_by(IncidentNeed.id)
    ).all()
    totals = defaultdict(dict)
    for nid, status, qty, stamp in db.session.execute(
        db.select(
            IncidentPledge.need_id,
            IncidentPledge.status,
            db.func.sum(IncidentPledge.quantity),
            db.func.max(IncidentPledge.updated_at),
        )
        .join(IncidentNeed)
        .where(IncidentNeed.incident_id.in_(ids))
        .group_by(IncidentPledge.need_id, IncidentPledge.status)
    ):
        totals[nid][status] = (qty, stamp)
    duties = defaultdict(Counter)
    working = defaultdict(set)
    for nid, vid, status, iid in db.session.execute(
        db.select(
            IncidentDuty.need_id, IncidentDuty.volunteer_id, IncidentDuty.status, IncidentNeed.incident_id
        )
        .join(IncidentNeed)
        .where(IncidentNeed.incident_id.in_(ids))
    ):
        duties[nid][status] += 1
        if status in ACTIVE:
            working[nid].add(vid)
            results[iid]["assigned_ids"].add(vid)
    workers = available_workers(skills_only=True) if any(n.kind == "staff" for n in needs) else []
    for n in needs:
        if n.kind == "supply":
            if n.request_code:
                row = linked_rows.get((n.request_code, n.category, n.specification))
                if row is not None:
                    row.pledged = totals[n.id].get("pledged", (0, None))[0]
                continue
            row = Supply(n.category, n.specification, n.urgency, n.updated_at, n.id, required=n.quantity)
            for state in ("pledged", "allocated", "delivered"):
                if state in totals[n.id]:
                    qty, stamp = totals[n.id][state]
                    setattr(row, state, qty)
                    row.updated_at = max(row.updated_at, stamp)
            results[n.incident_id]["supplies"].append(row)
        else:
            count = len(working[n.id])
            eligible = sum(
                STAFF[n.category] in v.skills and v.id not in working[n.id] for v, _ in workers
            )
            results[n.incident_id]["staff"].append(
                dict(
                    need=n,
                    skill=STAFF[n.category],
                    assigned=count,
                    available=eligible,
                    remaining=max(0, int(n.quantity) - count),
                    statuses=duties[n.id],
                )
            )
    return results
