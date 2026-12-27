"""Private inventory and allocation workspaces."""

from uuid import uuid4

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import EmergencyRequest, Resource, ResourceAllocation, Role
from app.models.allocation import AllocationEvent
from app.requests.services import REVIEWERS
from app.services.permissions import roles_required
from app.volunteers.matching import MATCHABLE
from app.volunteers.services import lock_dispatch
from .forms import CATALOG, ConfirmForm, EditStockForm, NeedForm, RegisterStockForm
from .services import (committed_quantities, confirm, deliver_allocation, offering_stock, open_report, priority_order, recommendations,
                       requirements, save_need, update_inventory)

bp = Blueprint("resources", __name__, url_prefix="/resources")
CONTRIBUTORS = (Role.NGO, Role.DONOR)


@bp.after_request
def private(response):
    response.cache_control.no_store = True
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@bp.context_processor
def catalog():
    return {"catalog": CATALOG}


@bp.get("/")
@roles_required(*CONTRIBUTORS, *REVIEWERS)
def inventory():
    query = db.select(Resource).options(joinedload(Resource.contributor))
    if not current_user.has_role(*REVIEWERS):
        query = query.filter_by(contributor_id=current_user.id)
    page = db.paginate(query.order_by(Resource.updated_at.desc(), Resource.id.desc()), per_page=25)
    return render_template("resources/inventory.html", page=page, contributor=current_user.has_role(*CONTRIBUTORS))


@bp.route("/new", methods=["GET", "POST"])
@roles_required(*CONTRIBUTORS)
def register():
    form = RegisterStockForm(data={"low_stock_threshold": 5})
    if form.validate_on_submit():
        kind = form.resource_type.data
        stock = Resource(resource_code=uuid4().hex, resource_type=kind, unit=CATALOG[kind][1],
                         specification=form.specification.data, contributor_id=current_user.id,
                         ngo=current_user.ngo_profile if current_user.has_role(Role.NGO) else None)
        update_inventory(stock, form, 0)
        db.session.add(stock)
        db.session.commit()
        flash("Stock registered.", "success")
        return redirect(url_for("resources.inventory"))
    return render_template("resources/stock.html", form=form, stock=None)


@bp.route("/<code>/edit", methods=["GET", "POST"])
@roles_required(*CONTRIBUTORS)
def edit(code):
    if request.method == "POST":
        lock_dispatch()
    stock = db.first_or_404(db.select(Resource).filter_by(resource_code=code, contributor_id=current_user.id))
    form = EditStockForm(obj=stock, data={"offered": offering_stock(stock)})
    if form.validate_on_submit():
        if form.version.data != stock.version:
            abort(409, "This inventory changed. Reload before saving.")
        update_inventory(stock, form, stock.quantity - stock.available_quantity)
        stock.version += 1
        db.session.commit()
        flash("Inventory updated.", "success")
        return redirect(url_for("resources.inventory"))
    return render_template("resources/stock.html", form=form, stock=stock)


@bp.get("/history")
@roles_required(*CONTRIBUTORS, *REVIEWERS)
def history():
    query = db.select(AllocationEvent).join(Resource).options(joinedload(AllocationEvent.resource),
                                                             joinedload(AllocationEvent.actor))
    if not current_user.has_role(*REVIEWERS):
        query = query.where(Resource.contributor_id == current_user.id)
    page = db.paginate(query.order_by(AllocationEvent.id.desc()), per_page=30)
    return render_template("resources/history.html", page=page)


@bp.get("/queue")
@roles_required(*REVIEWERS)
def queue():
    query = db.select(EmergencyRequest).where(EmergencyRequest.duplicate_of_id.is_(None),
        EmergencyRequest.status.in_(MATCHABLE)).order_by(priority_order(), EmergencyRequest.submitted_at,
                                                         EmergencyRequest.id)
    return render_template("resources/queue.html", page=db.paginate(query, per_page=25))


def allocation_page(report, form):
    totals = requirements(report)
    committed = committed_quantities(report)
    return render_template("resources/allocate.html", report=report, totals=totals, committed=committed,
        offers=recommendations(report, totals, committed), active=open_report(report), form=form,
        new_key=lambda: uuid4().hex)


@bp.get("/requests/<code>")
@roles_required(*REVIEWERS)
def allocate(code):
    report = db.first_or_404(db.select(EmergencyRequest).filter_by(request_code=code))
    return allocation_page(report, NeedForm())


@bp.post("/requests/<code>/needs")
@roles_required(*REVIEWERS)
def need(code):
    lock_dispatch()
    report = db.first_or_404(db.select(EmergencyRequest).filter_by(request_code=code))
    form = NeedForm()
    if not form.validate_on_submit():
        return allocation_page(report, form), 400
    save_need(report, form, current_user)
    db.session.commit()
    flash("Required quantity saved.", "success")
    return redirect(url_for("resources.allocate", code=code))


@bp.post("/requests/<code>/confirm/<resource_code>")
@roles_required(*REVIEWERS)
def approve(code, resource_code):
    form = ConfirmForm()
    if not form.validate_on_submit():
        abort(400, "Enter a valid positive quantity and submit the confirmation form.")
    lock_dispatch()
    report = db.first_or_404(db.select(EmergencyRequest).filter_by(request_code=code))
    stock = db.first_or_404(db.select(Resource).filter_by(resource_code=resource_code))
    confirm(report, stock, current_user, quantity=form.quantity.data, operation_key=form.operation_key.data,
            expected_version=form.expected_version.data, expected_remaining=form.expected_remaining.data)
    db.session.commit()
    flash("Allocation confirmed.", "success")
    return redirect(url_for("resources.allocate", code=code))

@bp.post("/requests/<code>/allocations/<int:aid>/deliver")
@roles_required(*REVIEWERS)
def deliver(code,aid):
    lock_dispatch()
    allocation=db.first_or_404(db.select(ResourceAllocation).join(EmergencyRequest).where(
        ResourceAllocation.id==aid,EmergencyRequest.request_code==code))
    deliver_allocation(allocation,current_user)
    db.session.commit()
    return redirect(url_for("resources.allocate",code=code))
