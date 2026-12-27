"""Calculate recommendations without reserving stock. Callers lock before writes."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from flask import abort

from app.extensions import db
from app.models import EmergencyRequest, Resource, ResourceAllocation
from app.models.allocation import AllocationEvent, COMMITTED, ResourceNeed
from app.requests.lifecycle import set_request_state
from app.services.notifications import notify
from app.services.geo import distance_km
from app.volunteers.matching import MATCHABLE
from .forms import CATALOG, SPECIFIC

OPEN_STOCK = ("available", "low_stock")


def priority_order():
    priority = db.func.coalesce(EmergencyRequest.final_priority, EmergencyRequest.recommended_priority)
    return db.case({"critical": 0, "high": 1, "medium": 2, "low": 3}, value=priority, else_=4)


def open_report(report):
    return report.duplicate_of_id is None and report.status in MATCHABLE


def stock_status(resource, offered):
    if not offered:
        return "inactive"
    if not resource.available_quantity:
        return "unavailable"
    if resource.available_quantity <= resource.low_stock_threshold:
        return "low_stock"
    return "available"


def offering_stock(resource):
    return resource.availability_status in OPEN_STOCK or (
        resource.availability_status == "unavailable" and resource.available_quantity == 0)


def update_inventory(resource, form, allocated):
    validate_unit(resource.resource_type, form.quantity.data)
    if form.quantity.data < allocated:
        abort(409, "Total stock cannot be less than the quantity already allocated.")
    resource.quantity = form.quantity.data
    resource.available_quantity = resource.quantity - allocated
    for field in ("storage_location", "district", "latitude", "longitude", "low_stock_threshold"):
        setattr(resource, field, form[field].data)
    resource.availability_status = stock_status(resource, form.offered.data)


def intake_requirements(report):
    """Inherit intake quantities only when the reported and inventory units agree."""
    totals = {}
    intake = report.assistance_quantities or {}
    for source, category in (("food", "food"), ("water", "drinking_water")):
        if intake.get(source):
            totals[category, ""] = Decimal(str(intake[source]))
    return totals


def requirements(report):
    totals = intake_requirements(report)
    for need in db.session.scalars(db.select(ResourceNeed).filter_by(request_id=report.id)):
        totals[need.resource_type, need.specification] = need.quantity
    return totals


def committed_quantities(report):
    stock = Resource
    rows = db.session.execute(db.select(stock.resource_type, stock.specification, stock.unit,
        db.func.sum(ResourceAllocation.allocated_quantity)).join(ResourceAllocation)
        .where(ResourceAllocation.request_id == report.id, ResourceAllocation.status.in_(COMMITTED))
        .group_by(stock.resource_type, stock.specification, stock.unit))
    return {(kind, spec): qty for kind, spec, unit, qty in rows if unit == CATALOG[kind][1]}


def save_need(report, form, actor):
    if not open_report(report):
        abort(409, "This request is closed.")
    key = (form.resource_type.data, form.specification.data)
    validate_unit(key[0], form.quantity.data)
    if form.quantity.data < committed_quantities(report).get(key, 0):
        abort(409, "Required quantity cannot be lower than the confirmed allocation.")
    need = db.session.scalar(db.select(ResourceNeed).filter_by(
        request_id=report.id, resource_type=key[0], specification=key[1]))
    if need is None:
        need = ResourceNeed(request_id=report.id, resource_type=key[0], specification=key[1])
        db.session.add(need)
    need.quantity = form.quantity.data
    need.updated_by_id = actor.id


@dataclass
class Offer:
    stock: Resource
    quantity: Decimal
    distance: float | None
    same_district: bool
    coverage: Decimal

    def ranking(self):
        # Prefer complete coverage, then nearest measured distance. Without coordinates,
        # a matching district takes precedence over an unknown or different district.
        return (-self.coverage, self.distance is None,
                self.distance if self.distance is not None else float("inf"), not self.same_district, self.stock.id)


def recommendations(report, totals, committed):
    if not open_report(report):
        return {}
    offers = {}
    delivered = {row.resource_id for row in report.resource_allocations if row.status == "fulfilled"}
    query = db.select(Resource).where(Resource.availability_status.in_(OPEN_STOCK), Resource.available_quantity > 0,
                                     Resource.resource_type.in_({key[0] for key in totals}))
    for stock in db.session.scalars(query):
        key = (stock.resource_type, stock.specification)
        remaining = totals.get(key, 0) - committed.get(key, 0)
        if remaining <= 0 or stock.id in delivered or not compatible(stock):
            continue
        quantity = min(stock.available_quantity, remaining)
        offer = Offer(stock, quantity, distance_km(report, stock), stock.district == report.district,
                      quantity / remaining)
        offers.setdefault(key, []).append(offer)
    for candidates in offers.values():
        candidates.sort(key=Offer.ranking)
    return offers


def compatible(stock):
    return stock.unit == CATALOG[stock.resource_type][1] and (stock.resource_type not in SPECIFIC or bool(stock.specification))


def validate_unit(kind, quantity):
    if kind != "drinking_water" and quantity != quantity.to_integral_value():
        abort(400, f"Enter a whole number of {CATALOG[kind][1]}.")


def commit_stock(stock, quantity):
    """Debit a confirmed commitment under the shared allocation transaction lock."""
    if stock.availability_status not in OPEN_STOCK or not 0 < quantity <= stock.available_quantity:
        abort(409, "Insufficient available stock.")
    stock.available_quantity -= quantity
    stock.availability_status = stock_status(stock, True)
    stock.version += 1


def confirm(report, stock, actor, *, quantity, operation_key, expected_version, expected_remaining):
    """Recheck both demand and stock under the same transaction lock used by duplicate removal."""
    validate_unit(stock.resource_type, quantity)
    previous = db.session.scalar(db.select(AllocationEvent).filter_by(operation_key=operation_key))
    if previous:
        if (previous.request_code, previous.resource_id, previous.quantity, previous.actor_id) != (
                report.request_code, stock.id, quantity, actor.id):
            abort(409, "This confirmation has already been used.")
        return
    if not open_report(report) or stock.availability_status not in OPEN_STOCK or not compatible(stock):
        abort(409, "This request or stock is no longer eligible.")
    key = (stock.resource_type, stock.specification)
    total = requirements(report).get(key, 0)
    remaining = total - committed_quantities(report).get(key, 0)
    if stock.version != expected_version or remaining != expected_remaining:
        abort(409, "The recommendation has changed. Reload before confirming.")
    if quantity <= 0 or quantity > min(remaining, stock.available_quantity):
        abort(409, "Stock or outstanding need has changed. Reload the recommendations.")
    allocation = db.session.scalar(db.select(ResourceAllocation).filter_by(request_id=report.id, resource_id=stock.id))
    if allocation is None:
        allocation = ResourceAllocation(request_id=report.id, resource_id=stock.id, allocated_quantity=0)
        db.session.add(allocation)
    if allocation.status == "fulfilled":
        abort(409, "This lot has already been delivered for this request.")
    previous_quantity = allocation.allocated_quantity if allocation.status == "confirmed" else 0
    allocation.allocated_quantity = previous_quantity + quantity
    allocation.requested_quantity = total
    allocation.status = "confirmed"
    allocation.confirmed_by_id = actor.id
    allocation.confirmed_at = datetime.now(timezone.utc)
    commit_stock(stock, quantity)
    db.session.add(AllocationEvent(resource=stock, request_code=report.request_code, actor_id=actor.id,
        action="confirmed", quantity=quantity, balance_after=stock.available_quantity, operation_key=operation_key))
    notify("resource_allocation", f"Allocation confirmed for {quantity} {stock.unit}.",
           report=report, allocation=allocation, reviewers=True, participants=True, recipients=[stock.contributor_id])
    if report.status == "verified":
        set_request_state(report, "assigned", actor, "Resource allocation confirmed.")


def deliver_allocation(allocation, actor):
    """Confirm receipt of the entire stock lot allocated to one request."""
    from app.models.incident import IncidentPledge
    if allocation.status != "confirmed":
        abort(409, "Only a confirmed allocation can be delivered.")
    allocation.status = "fulfilled"
    db.session.execute(db.update(IncidentPledge).where(IncidentPledge.allocation_id==allocation.id,
        IncidentPledge.status=="allocated").values(status="delivered"))
    notify("resource_allocation", "The coordinator confirmed delivery of the allocated stock lot.",
           report=allocation.request, allocation=allocation, reviewers=True, recipients=[allocation.resource.contributor_id])


def release_confirmed_stock(report, reviewer_id):
    from app.models.incident import IncidentNeed, IncidentPledge
    related = db.select(IncidentNeed.id).where(IncidentNeed.request_code==report.request_code)
    db.session.execute(db.update(IncidentPledge).where(IncidentPledge.need_id.in_(related),
        IncidentPledge.status.in_(("pledged","allocated"))).values(status="declined"))
    for allocation in report.resource_allocations:
        if allocation.status != "confirmed":
            continue
        stock = allocation.resource
        offered = offering_stock(stock)
        stock.available_quantity += allocation.allocated_quantity
        if stock.available_quantity > stock.quantity:
            abort(409, "This lot needs inventory reconciliation before its allocation can be released.")
        stock.availability_status = stock_status(stock, offered)
        stock.version += 1
        allocation.status = "cancelled"
        db.session.add(AllocationEvent(resource=stock, request_code=report.request_code, actor_id=reviewer_id,
            action="released", quantity=allocation.allocated_quantity, balance_after=stock.available_quantity,
            operation_key=uuid4().hex))
        if report.status == "rejected":
            notify("resource_allocation", "The allocation was released following request review.",
                   report=report, allocation=allocation, reviewers=True, recipients=[stock.contributor_id])
