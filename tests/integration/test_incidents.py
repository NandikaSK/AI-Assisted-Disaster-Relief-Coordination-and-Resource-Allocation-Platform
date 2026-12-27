"""Exercise incident publication, aggregate privacy, commitments and approved staffing."""

import json
import re
from pathlib import Path
from uuid import uuid4

from app.extensions import db
from app.models import Resource
from app.models.incident import (
    DisasterIncident,
    IncidentDuty,
    IncidentNeed,
    IncidentPledge,
    IncidentUpdate,
)
from app.requests.forms import DISTRICTS
from tests.integration.test_resources import request_emergency, stock_fields, users
from tests.integration.test_volunteers import profile_fields


def incident_fields(**changes):
    return (
        dict(
            name="Test river flood",
            disaster_type="Flood",
            district="Wayanad",
            location="River valley",
            latitude="11.612345",
            longitude="76.145678",
            description="Flood assessment",
            situation="Review underway",
            accessibility="Road access unknown",
            reported_at="2026-01-10T09:00",
            severity="high",
            status="active",
            source="District review team",
        )
        | changes
    )


def publish(sessions, **changes):
    authority = sessions["authority"]
    result = authority.post("/incidents/new", data=incident_fields(**changes))
    assert result.status_code == 302, result.data
    assert authority.post(result.location + "/verify").status_code == 302
    return result.location


def test_kerala_boundaries():
    path = Path("app/static/data/kerala-districts.geojson")
    data = json.loads(path.read_text())
    assert {f["properties"]["name"] for f in data["features"]} == set(DISTRICTS)
    assert len(data["features"]) == 14
    for feature in data["features"]:
        g = feature["geometry"]
        polygons = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for polygon in polygons:
            for ring in polygon:
                assert len(ring) >= 4 and ring[0] == ring[-1]
                assert all(74 < x < 78 and 8 < y < 14 for x, y in ring)


def test_publication_impact_and_request_links(app, client):
    sessions = users(app)
    authority = sessions["authority"]
    assert client.get("/incidents/").status_code == 200
    assert sessions["donor"].post("/incidents/new", data=incident_fields()).status_code == 403
    url = authority.post("/incidents/new", data=incident_fields()).location
    assert b"Test river flood" not in client.get("/").data
    assert client.get(url).status_code == 404 and not client.get("/incidents/feed").json["records"]
    assert len(authority.get("/incidents/feed").json["records"]) == 1
    assert authority.post(url + "/verify").status_code == 302
    assert b"Test river flood" in client.get("/").data
    record = client.get("/incidents/feed").json["records"][0]
    assert record["point"] == [11.61, 76.15]
    for _ in range(2):
        code = request_emergency(client)
        assert authority.post(url + "/requests", data={"action": "link", "code": code}).status_code == 302
    assert b"Requests received 2" in client.get(url).data
    assert b"North entrance" not in client.get(url).data and code.encode() not in client.get(url).data
    assert b"Unknown" in client.get(url).data and b"Review similarity evidence" in authority.get(url).data
    form = dict(
        previous="0",
        source="District assessment",
        confidence="verified",
        injured="0",
        affected="8",
        fatalities="0",
    )
    assert sessions["volunteer"].post(url + "/impact", data=form).status_code == 403
    assert authority.post(url + "/impact", data=form | {"confidence": "reported"}).status_code == 400
    assert authority.post(url + "/impact", data=form).status_code == 302
    assert authority.post(url + "/impact", data=form).status_code == 409
    with app.app_context():
        latest = db.session.scalar(db.select(IncidentUpdate).where(IncidentUpdate.impact.is_not(None)))
        assert (
            latest.impact["missing"] is None
            and latest.impact["affected"] == 8
            and latest.impact["injured"] == 0
        )
        previous = str(latest.id)
    assert (
        authority.post(url + "/impact", data=form | {"previous": previous, "injured": "2"}).status_code
        == 302
    )
    assert b"Authority #" in authority.get(url).data and b"Authority #" not in client.get(url).data
    revision = re.search(rb'name="revision" value="([^"]+)"', authority.get(url + "/edit").data)[1].decode()
    assert (
        authority.post(
            url + "/edit", data=incident_fields(status="resolved", latitude="", longitude="", revision=revision)
        ).status_code
        == 302
    )
    assert authority.post(url + "/edit", data=incident_fields(revision=revision)).status_code == 409
    row = client.get("/incidents/feed").json["records"][0]
    assert row["status"] == "resolved" and row["point"] is None


def test_contribution_and_inventory_accounting(app, client):
    sessions = users(app)
    authority, donor, ngo = sessions["authority"], sessions["donor"], sessions["ngo"]
    url = publish(sessions)
    assert donor.post("/resources/new", data=stock_fields()).status_code == 302
    assert (
        authority.post(
            url + "/needs/supply", data=dict(category="food", quantity="8", urgency="high")
        ).status_code
        == 302
    )
    with app.app_context():
        nid = db.session.scalar(db.select(IncidentNeed.id))
        stock = db.session.scalar(db.select(Resource.resource_code))
    post = url + f"/needs/{nid}/pledge"
    fields = dict(key=uuid4().hex, quantity="5", stock=stock)
    assert ngo.post(post, data=fields).status_code == 404
    assert donor.post(post, data=fields).status_code == 302
    assert donor.post(post, data=fields).status_code == 302
    assert donor.post(post, data=fields | {"quantity": "3"}).status_code == 409
    with app.app_context():
        p = db.session.scalar(db.select(IncidentPledge))
        pid = p.id
        assert p.stock.available_quantity == 10 and p.status == "pledged"
    base = url + f"/pledges/{pid}/"
    assert donor.post(base + "approve").status_code == 403
    assert authority.post(base + "approve").status_code == 302
    assert authority.post(base + "approve").status_code == 409
    assert authority.post(base + "deliver").status_code == 302
    with app.app_context():
        p = db.session.get(IncidentPledge, pid)
        assert p.stock.available_quantity == 5 and p.status == "delivered"
    assert b"62% delivered" in client.get(url).data
    assert b"Delivered" in donor.get("/incidents/my-work").data
    assert b"No incident activity" in ngo.get("/incidents/my-work").data
    assert b"Contribution" in donor.get("/notifications/").data


def test_interest_qualification_capacity_and_progress(app, client):
    sessions = users(app)
    v, a = sessions["volunteer"], sessions["authority"]
    url = publish(sessions)
    assert (
        v.post(
            "/volunteers/profile",
            data=profile_fields(skills=["Rescue support"], assistance_categories=["rescue"]),
        ).status_code
        == 302
    )
    assert (
        a.post(
            url + "/needs/staff",
            data=dict(category="Trained rescue personnel", quantity=1, urgency="critical"),
        ).status_code
        == 302
    )
    with app.app_context():
        nid = db.session.scalar(db.select(IncidentNeed.id))
    assert v.post(url + f"/needs/{nid}/interest").status_code == 302
    with app.app_context():
        d = db.session.scalar(db.select(IncidentDuty))
        assert d.status == "interested"
        route = url + f"/duties/{d.id}/"
    assert v.post(route + "accept").status_code == 409
    assert a.post(route + "approve").status_code == 400
    assert (
        a.post(route + "approve", data={"qualification": "District team checked credentials"}).status_code
        == 302
    )
    for action in ("accept", "start", "finish"):
        assert v.post(route + action).status_code == 302
    assert b"Completed" in v.get("/incidents/my-work").data
    assert b"District team checked" not in client.get(url).data


def test_linked_request_contribution_uses_existing_allocation(app, client):
    sessions = users(app)
    authority, donor = sessions["authority"], sessions["donor"]
    url = publish(sessions)
    code = request_emergency(client)
    assert authority.post(url + "/requests", data={"action": "link", "code": code}).status_code == 302
    assert donor.post("/resources/new", data=stock_fields()).status_code == 302
    with app.app_context():
        lot = db.session.scalar(db.select(Resource.resource_code))
    form = {"key": uuid4().hex, "quantity": "4", "stock": lot}
    endpoint = url + f"/request-supplies/{code}/pledge"
    assert donor.post(endpoint, data=form).status_code == 302
    assert donor.post(endpoint, data=form).status_code == 302
    with app.app_context():
        pid = db.session.scalar(db.select(IncidentPledge.id))
    assert authority.post(url + f"/pledges/{pid}/approve").status_code == 302
    assert authority.post(url + "/requests", data={"action": "unlink", "code": code}).status_code == 409
    with app.app_context():
        pledge = db.session.get(IncidentPledge, pid)
        aid = pledge.allocation_id
        assert aid and pledge.stock.available_quantity == 6
    assert authority.post(f"/resources/requests/{code}/allocations/{aid}/deliver").status_code == 302
    with app.app_context():
        from app.incidents.summary import summaries

        iid = db.session.scalar(db.select(DisasterIncident.id))
        (food,) = [s for s in summaries([iid])[iid]["supplies"] if s.category == "food"]
        assert (food.required, food.pledged, food.allocated, food.delivered, food.remaining) == (
            9,
            0,
            0,
            4,
            5,
        )
        assert db.session.get(IncidentPledge, pid).status == "delivered"
