"""Exercise stock ownership, recommendation, atomic approval and duplicate cleanup."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
import re

import pytest
from sqlalchemy import event

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import DuplicateFlag, EmergencyRequest, Resource, ResourceAllocation, User
from app.models.allocation import AllocationEvent
from app.resources.forms import CATALOG


def users(app):
    sessions = {}
    for number, role in enumerate(("ngo", "donor", "authority", "admin", "volunteer")):
        with app.app_context():
            user = User(role=role, email=f"{role}@example.org", full_name=f"{role} member", phone=f"912340000{number}")
            user.set_password("StockPassword123")
            db.session.add(user)
            db.session.commit()
        session = app.test_client()
        response = session.post("/auth/login", data={"email":f"{role}@example.org", "password":"StockPassword123"})
        assert response.status_code == 302
        sessions[role] = session
    return sessions


def request_emergency(client, **changes):
    fields = dict(affected_person_name="Resident", contact_number="9876543210", disaster_type="Flood",
        description="Water entering the school", district="Wayanad", location_description="North entrance",
        latitude="11.6", longitude="76.1", reported_severity="High", people_affected=5, children_count=0,
        elderly_count=0, trapped_count=0, other_vulnerable_count=0, food=9, water=4, medical=2, rescue=0,
        shelter=0, required_assistance="Meals and water") | changes
    receipt = client.post("/requests/new", data=fields)
    assert receipt.status_code == 302
    return re.search(rb"<code>([0-9a-f]{32})</code>",client.get(receipt.location).data)[1].decode()


def stock_fields(**changes):
    return dict(resource_type="food", quantity="10", storage_location="School depot", district="Wayanad",
                latitude="11.6", longitude="76.1", offered="y", low_stock_threshold="4") | changes


def confirmation(page, lot):
    target = re.search(r'<form[^>]+action="([^"]+/confirm/' + lot + r')"[^>]*>(.*?)</form>',
                       page.get_data(as_text=True), re.S)
    assert target, "Confirmation form missing"
    return target[1], dict(re.findall(r'name="([^"]+)"[^>]*?value="([^"]*)"', target[2]))


def test_inventory_and_allocation_workflow(app):
    sessions = users(app)
    ngo, donor, authority = (sessions[r] for r in ("ngo","donor","authority"))
    assert app.test_client().get("/resources/").status_code == 302
    assert sessions["volunteer"].get("/resources/").status_code == 403
    assert ngo.get("/resources/queue").status_code == 403
    assert b"Register stock" in ngo.get("/resources/").data
    assert b"Temporary shelter materials" in ngo.get("/resources/new").data
    assert ngo.post("/resources/new", data=stock_fields()).status_code == 302
    assert donor.post("/resources/new", data=stock_fields(storage_location="Coastal depot",latitude="10.1",
                                                         longitude="76.2")).status_code == 302
    code = request_emergency(app.test_client())
    work = "/resources/requests/" + code
    with app.app_context():
        near, far = db.session.scalars(db.select(Resource).order_by(Resource.id)).all()
        lot, other_lot = near.resource_code, far.resource_code
    assert other_lot.encode() not in ngo.get("/resources/").data
    assert b"Update inventory" in ngo.get(f"/resources/{lot}/edit").data
    assert lot.encode() in authority.get("/resources/").data
    assert donor.post(f"/resources/{lot}/edit", data=stock_fields(version=1)).status_code == 404
    assert work.encode() in authority.get("/requests/" + code).data
    page = authority.get(work)
    assert page.data.index(b"School depot") < page.data.index(b"Coastal depot")
    assert b"0.0 km" in page.data and b"Medicines" in page.data
    approve, data = confirmation(page, lot)
    _, stale_other = confirmation(page, other_lot)
    assert Decimal(data["quantity"]) == 9
    assert ngo.post(approve, data=data).status_code == 403
    assert authority.post(approve, data=data | {"quantity":10}).status_code == 409
    assert authority.post(approve, data=data | {"quantity":"NaN"}).status_code == 400
    app.config["WTF_CSRF_ENABLED"] = True
    assert authority.post(approve, data=data | {"csrf_token":""}).status_code == 400
    data["quantity"] = "6"
    def fail_audit_insert(mapper, connection, target):
        raise RuntimeError("Simulated audit storage failure")
    event.listen(AllocationEvent, "before_insert", fail_audit_insert)
    try:
        with pytest.raises(RuntimeError, match="audit storage failure"):
            authority.post(approve, data=data)
    finally:
        event.remove(AllocationEvent, "before_insert", fail_audit_insert)
    with app.app_context():
        assert db.session.scalar(db.select(Resource).filter_by(resource_code=lot)).available_quantity == 10
        assert db.session.scalar(db.select(ResourceAllocation)) is None
    assert authority.post(approve, data=data).status_code == 302
    assert authority.post(approve, data=data).status_code == 302
    app.config["WTF_CSRF_ENABLED"] = False
    assert authority.post(work + "/confirm/" + other_lot, data=stale_other | {"quantity":1}).status_code == 409
    with app.app_context():
        stock = db.session.scalar(db.select(Resource).filter_by(resource_code=lot))
        assert (stock.quantity,stock.available_quantity,stock.availability_status) == (10,4,"low_stock")
        assert db.session.scalar(db.select(ResourceAllocation)).allocated_quantity == 6
        assert len(db.session.scalars(db.select(AllocationEvent)).all()) == 1
    assert b"Low Stock" in ngo.get("/resources/").data
    assert code.encode() in ngo.get("/resources/history").data
    assert code.encode() not in donor.get("/resources/history").data
    edit = f"/resources/{lot}/edit"
    assert ngo.post(edit, data=stock_fields(version=1,quantity=20)).status_code == 409
    assert ngo.post(edit, data=stock_fields(version=2,quantity=5)).status_code == 409
    assert ngo.post(edit, data=stock_fields(version=2,quantity=15)).status_code == 302
    assert authority.post(work + "/needs",data={"resource_type":"food","quantity":5}).status_code == 409
    approve, more = confirmation(authority.get(work), lot)
    assert Decimal(more["quantity"]) == 3
    assert authority.post(approve,data=more).status_code == 302
    assert b"/confirm/" + lot.encode() not in authority.get(work).data
    with app.app_context():
        assert db.session.scalar(db.select(ResourceAllocation)).allocated_quantity == 9
        assert db.session.scalar(db.select(Resource).filter_by(resource_code=lot)).available_quantity == 6


def test_categories_units_availability_and_priority(app):
    sessions = users(app)
    admin, donor = sessions["admin"], sessions["donor"]
    guest = app.test_client()
    first = request_emergency(guest)
    second = request_emergency(guest)
    admin.post(f"/requests/{first}/priority", data={"final_priority":"low"})
    admin.post(f"/requests/{second}/priority", data={"final_priority":"critical"})
    queue = admin.get("/resources/queue")
    assert queue.data.index(second.encode()) < queue.data.index(first.encode())
    for kind in CATALOG:
        assert donor.post("/resources/new", data=stock_fields(resource_type=kind,specification="KIT A")).status_code == 302
    assert donor.post("/resources/new",data=stock_fields(latitude="91")).status_code == 200
    assert donor.post("/resources/new",data=stock_fields(resource_type="medicines")).status_code == 200
    with app.app_context():
        stocks = db.session.scalars(db.select(Resource)).all()
        assert len(stocks) == 8
        med = next(stock.resource_code for stock in stocks if stock.resource_type=="medicines")
    work = "/resources/requests/" + second
    assert med.encode() not in admin.get(work).data
    assert admin.post(work+"/needs",data=dict(resource_type="medicines",specification="kit B",quantity=4)).status_code == 302
    assert med.encode() not in admin.get(work).data
    assert admin.post(work+"/needs",data=dict(resource_type="medicines",specification="Kit A",quantity=4)).status_code == 302
    path, data = confirmation(admin.get(work), med)
    fields = stock_fields(version=1)
    fields.pop("offered")
    assert donor.post(f"/resources/{med}/edit",data=fields).status_code == 302
    assert med.encode() not in admin.get(work).data
    assert admin.post(path,data=data).status_code == 409
    with app.app_context():
        report = db.session.scalar(db.select(EmergencyRequest).filter_by(request_code=second))
        report.status = "completed"
        db.session.commit()
    assert admin.post(work+"/needs",data=dict(resource_type="food",quantity=3)).status_code == 409
    assert b"/confirm/" not in admin.get(work).data


def test_confirmed_duplicate_releases_stock_and_preserves_history(app):
    sessions = users(app)
    first = request_emergency(app.test_client())
    newer = request_emergency(app.test_client())
    admin = sessions["admin"]
    sessions["ngo"].post("/resources/new",data=stock_fields(quantity=9))
    with app.app_context():
        lot = db.session.scalar(db.select(Resource)).resource_code
        flag_id = db.session.scalar(db.select(DuplicateFlag)).id
    path, data = confirmation(admin.get("/resources/requests/"+newer), lot)
    assert admin.post(path,data=data).status_code == 302
    assert admin.post(f"/authority/duplicates/{flag_id}/review",data={"decision":"confirmed"}).status_code == 302
    assert admin.get("/requests/"+newer).status_code == 404
    assert confirmation(admin.get("/resources/requests/"+first), lot)
    with app.app_context():
        stock = db.session.scalar(db.select(Resource))
        assert (stock.available_quantity,stock.quantity) == (9,9)
        events = db.session.scalars(db.select(AllocationEvent).order_by(AllocationEvent.id)).all()
        assert [(e.action,e.quantity,e.balance_after,e.request_code) for e in events] == [
            ("confirmed",9,0,newer),("released",9,9,newer)]
        assert db.session.scalar(db.select(ResourceAllocation)) is None


@pytest.mark.parametrize("shared_lot", [True, False], ids=["last-stock","last-requested-units"])
def test_competing_confirmations(tmp_path, monkeypatch, shared_lot):
    uri = "sqlite:///" + (tmp_path/"concurrent.sqlite").as_posix()
    monkeypatch.setattr(TestingConfig, "SQLALCHEMY_DATABASE_URI", uri)
    app = create_app("testing")
    with app.app_context():
        db.create_all()
    try:
        sessions = users(app)
        first = request_emergency(app.test_client())
        codes = [first, request_emergency(app.test_client()) if shared_lot else first]
        sessions["ngo"].post("/resources/new",data=stock_fields(quantity=9))
        if not shared_lot:
            sessions["donor"].post("/resources/new",data=stock_fields(quantity=9))
        with app.app_context():
            lots = db.session.scalars(db.select(Resource.resource_code).order_by(Resource.id)).all()
        if shared_lot:
            lots.append(lots[0])
        gate = Barrier(2)
        def approve(args):
            role, code, lot = args
            client = sessions[role]
            path, data = confirmation(client.get("/resources/requests/"+code), lot)
            gate.wait(timeout=10)
            return client.post(path,data=data).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(approve, zip(("authority","admin"), codes, lots)))
        assert sorted(outcomes) == [302,409]
        with app.app_context():
            assert db.session.scalar(db.select(db.func.sum(Resource.available_quantity))) == (0 if shared_lot else 9)
            assert db.session.scalar(db.select(db.func.sum(ResourceAllocation.allocated_quantity))) == 9
            assert len(db.session.scalars(db.select(AllocationEvent)).all()) == 1
    finally:
        with app.app_context():
            db.session.remove()
            db.engine.dispose()
