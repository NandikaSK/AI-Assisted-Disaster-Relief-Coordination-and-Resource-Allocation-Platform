"""Read-only operational measures for the authority dashboard."""

from collections import Counter, defaultdict

from sqlalchemy import literal, union_all
from sqlalchemy.orm import load_only

from app.extensions import db
from app.location.markers import request_entry
from app.models import (DuplicateFlag, EmergencyRequest, RequestStatusHistory, Resource,
                        ResourceAllocation, User, Volunteer, VolunteerAssignment)
from app.models.allocation import AllocationEvent, ResourceNeed
from app.models.assignment import AssignmentEvent
from app.models.emergency_request import PRIORITY_LEVELS, PriorityReview
from app.resources.forms import CATALOG
from app.resources.services import COMMITTED, OPEN_STOCK, compatible, intake_requirements, priority_order
from app.volunteers.matching import ACTIVE, MATCHABLE


PENDING = ("submitted", "priority_assigned", "under_verification")


def report_scope(district, priority, status):
    query = db.select(EmergencyRequest).where(EmergencyRequest.duplicate_of_id.is_(None))
    if district:
        query = query.where(EmergencyRequest.district == district)
    if priority:
        query = query.where(db.func.coalesce(EmergencyRequest.final_priority,
                                             EmergencyRequest.recommended_priority) == priority)
    if status:
        query = query.where(EmergencyRequest.status == status)
    return query


def volunteer_capacity(district):
    """Capacity includes work in other districts when checking each volunteer's limit."""
    workload = (db.select(VolunteerAssignment.volunteer_id,
                          db.func.count().label("occupied"))
                .where(VolunteerAssignment.status.in_(ACTIVE))
                .group_by(VolunteerAssignment.volunteer_id).subquery())
    query = (db.select(db.func.count(Volunteer.id),
                       db.func.count().filter(User.is_active, Volunteer.is_available,
                                              db.func.coalesce(workload.c.occupied, 0) < Volunteer.workload_limit))
             .select_from(Volunteer).join(Volunteer.user)
             .outerjoin(workload, workload.c.volunteer_id == Volunteer.id).where(User.role == "volunteer"))
    if district:
        query = query.where(Volunteer.district == district)
    return db.session.execute(query).one()


def resource_balance(reports, ids, district):
    """Compare compatible quantities across lots, preserving inventory units and specifications."""
    needs = {r.id: intake_requirements(r) for r in reports if r.status in MATCHABLE}
    for need in db.session.scalars(db.select(ResourceNeed).where(ResourceNeed.request_id.in_(ids))):
        if need.request_id in needs:
            needs[need.request_id][need.resource_type, need.specification] = need.quantity
    committed = defaultdict(Counter)
    lots, supplied = set(), set()
    records = (db.select(ResourceAllocation, Resource).join(Resource)
               .where(ResourceAllocation.request_id.in_(ids), ResourceAllocation.status.in_(COMMITTED)))
    for allocation, stock in db.session.execute(records):
        lots.add(stock.id)
        supplied.add(allocation.request_id)
        if stock.unit == CATALOG[stock.resource_type][1]:
            committed[allocation.request_id][stock.resource_type, stock.specification] += allocation.allocated_quantity
    waiting, outstanding = set(), Counter()
    for report_id, items in needs.items():
        for key, quantity in items.items():
            remaining = quantity - committed[report_id][key]
            if remaining > 0:
                waiting.add(report_id)
                outstanding[key] += remaining

    available = low = 0
    stock_query = db.select(Resource).where(Resource.availability_status.in_(OPEN_STOCK),
                                            Resource.available_quantity > 0)
    for stock in db.session.scalars(stock_query):
        if not district or stock.district == district:
            available += 1
            low += int(stock.availability_status == "low_stock")
        if compatible(stock):
            outstanding[stock.resource_type, stock.specification] -= stock.available_quantity
    shortages = [(CATALOG[kind][0], spec, amount, CATALOG[kind][1])
                 for (kind, spec), amount in sorted(outstanding.items()) if amount > 0]
    return {"Available stock lots": available, "Allocated stock lots": len(lots),
            "Low-stock lots": low, "Resource shortages": len(shortages)}, waiting, supplied, shortages


def recent_activity(scope):
    """Merge recorded events in the database so each source shares one chronological limit."""
    report = EmergencyRequest
    columns = scope.with_only_columns(report.id, report.request_code).subquery()
    def events(stamp, label, state):
        return db.select(stamp.label("stamp"), literal(label).label("kind"),
                         state.label("state"), columns.c.request_code.label("code"))

    status = RequestStatusHistory
    assignment = VolunteerAssignment
    movement = AllocationEvent
    history = union_all(
        events(report.submitted_at, "Request", literal("submitted")).join_from(
            columns, report, report.id == columns.c.id),
        events(status.changed_at, "Request", status.new_status).join_from(
            columns, status, status.request_id == columns.c.id).where(status.new_status != "submitted"),
        events(PriorityReview.reviewed_at, "Priority approved", PriorityReview.priority).join_from(
            columns, PriorityReview, PriorityReview.request_id == columns.c.id),
        events(AssignmentEvent.created_at, "Volunteer assignment", AssignmentEvent.status).join_from(
            columns, assignment, assignment.request_id == columns.c.id).join(
                AssignmentEvent, AssignmentEvent.assignment_id == assignment.id),
        events(movement.created_at, "Resource allocation", movement.action).join_from(
            columns, movement, movement.request_code == columns.c.request_code),
    ).subquery()
    return db.session.execute(db.select(history).order_by(history.c.stamp.desc(), history.c.code,
                              history.c.kind, history.c.state).limit(10)).all()


def overview(district="", priority="", status=""):
    report = EmergencyRequest
    scope = report_scope(district, priority, status)
    ids = scope.with_only_columns(report.id)
    reports = db.session.scalars(scope.options(load_only(
        report.request_code, report.voice_only, report.disaster_type, report.district, report.status,
        report.final_priority, report.recommended_priority, report.priority_source, report.submitted_at,
        report.latitude, report.longitude, report.assistance_quantities))
        .order_by(priority_order(), report.submitted_at, report.id)).all()
    priorities = Counter(r.final_priority or r.recommended_priority or "unassigned" for r in reports)
    districts = Counter(r.district or "Unspecified" for r in reports)
    statuses = Counter(r.status for r in reports)
    pending = sum(statuses[state] for state in PENDING)
    assignments = db.session.execute(db.select(VolunteerAssignment.request_id, VolunteerAssignment.volunteer_id,
        VolunteerAssignment.status).where(VolunteerAssignment.request_id.in_(ids),
                                         VolunteerAssignment.status.in_((*ACTIVE, "completed")))).all()
    active = [a for a in assignments if a.status in ACTIVE]
    handled = {a.request_id for a in assignments}
    total_volunteers, available = volunteer_capacity(district)
    resources, waiting, supplied, shortages = resource_balance(reports, ids, district)
    ongoing = supplied | {a.request_id for a in active}
    pairs = db.session.execute(db.select(DuplicateFlag.id, DuplicateFlag.similarity_score).where(
        DuplicateFlag.status == "pending", db.or_(DuplicateFlag.request_id.in_(ids),
                                                  DuplicateFlag.possible_duplicate_id.in_(ids)))
        .order_by(DuplicateFlag.created_at.desc(), DuplicateFlag.id.desc())).all()
    open_reports = [r for r in reports if r.status in MATCHABLE]
    queues = [
        ("Awaiting verification", "requests.detail", [r for r in reports if r.status in PENDING]),
        ("Awaiting volunteer assignment", "volunteers.matches", [r for r in open_reports if r.id not in handled]),
        ("Awaiting resource allocation", "resources.allocate", [r for r in open_reports if r.id in waiting]),
        ("Ongoing relief activities", "requests.detail", [r for r in open_reports
            if r.id in ongoing or r.status in ("in_progress", "assigned")]),
    ]
    distribution = {p.title(): priorities[p] for p in PRIORITY_LEVELS}
    if priorities["unassigned"]:
        distribution["Unassigned"] = priorities["unassigned"]
    return dict(
        emergency={"Total requests": len(reports), "Pending verification": pending,
                   "Verified": statuses["verified"], "Completed": statuses["completed"]},
        volunteers={"Total volunteers": total_volunteers, "Available volunteers": available,
                    "Assigned volunteers": len({a.volunteer_id for a in active}), "Active assignments": len(active)},
        resources=resources, shortages=shortages, queues=queues, pairs=pairs,
        charts={"priority": distribution, "district": dict(sorted(districts.items()))},
        entries=[request_entry(r, True) for r in reports if r.latitude is not None and r.longitude is not None],
        recent=sorted(reports, key=lambda r: (r.submitted_at, r.id), reverse=True)[:10],
        activity=recent_activity(scope))
