"""Map data, filters, and district statistics must share the same permission scope."""

import json
import re
from datetime import datetime, timezone

import pytest

from app.extensions import db
from app.models import EmergencyRequest, Resource, User, Volunteer, VolunteerAssignment
from app.requests.forms import VoiceReportForm


def entries(response):
    assert response.status_code == 200
    return json.loads(re.search(rb'<script id="map-data" type="application/json">(.*?)</script>',
                                response.data, re.S)[1])


@pytest.fixture
def operations(app):
    clients = {}
    with app.app_context():
        users = {}
        for i, role in enumerate(("authority", "admin", "volunteer", "ngo", "donor", "volunteer")):
            key = "second" if i == 5 else role
            user = User(full_name=key.title(), role=role, email=key+"@example.com", phone=f"981234560{i}")
            user.set_password("MapExample1234")
            db.session.add(user)
            users[key] = user
        db.session.flush()
        for name, latitude in (("volunteer", 11.62), ("second", None)):
            users[name].volunteer_profile = Volunteer(is_available=True, district="Wayanad",
                latitude=latitude, longitude=76.1 if latitude else None, skills=["Rescue support"],
                assistance_categories=["rescue"], workload_limit=3)
        reports = []
        for code, lat, status, final in (("assigned-map",11.6,"assigned","critical"),
                                        ("hidden-map",None,"submitted","low"),
                                        ("unknown-map",11.7,"submitted",None),
                                        ("closed-map",11.8,"completed","critical")):
            report = EmergencyRequest(request_code=code, district="Wayanad" if lat else "Idukki",
                latitude=lat, longitude=76.1 if lat else None, status=status,
                recommended_priority="critical", final_priority=final, rescue_required=True,
                affected_person_name="Private resident", contact_number="9777001111", disaster_type="Flood",
                description="Private narrative", location_description="Private house", reported_severity="High",
                required_assistance="Rescue")
            db.session.add(report)
            reports.append(report)
        db.session.add(VolunteerAssignment(request=reports[0], volunteer=users["volunteer"].volunteer_profile,
            status="accepted", approved_at=datetime.now(timezone.utc)))
        for i, (owner, kind, place, lat, state) in enumerate((
                ("ngo","food","Hill depot",11.65,"available"), ("ngo","blankets","Hill depot",11.65,"low_stock"),
                ("donor","food","Other depot",10.4,"available"), ("donor","food","Paused depot",11.9,"inactive"))):
            db.session.add(Resource(resource_code=f"lot{i}", contributor=users[owner], resource_type=kind,
                unit="blankets" if kind=="blankets" else "meals", district="Wayanad", storage_location=place,
                availability_status=state, quantity=5, available_quantity=5, latitude=lat, longitude=76.13))
        db.session.commit()
    for key in users:
        client = app.test_client()
        assert client.post("/auth/login", data={"email":key+"@example.com","password":"MapExample1234"}).status_code == 302
        clients[key] = client
    return clients


def test_roles_and_filters(app, operations):
    guest = app.test_client()
    assert "/auth/login" in guest.get("/map/").location
    assert "/auth/login" in guest.get("/map/matches/assigned-map").location
    auth = operations["authority"]
    response = auth.get("/map/")
    rows = entries(response)
    assert response.cache_control.no_store and response.headers["Referrer-Policy"] == "strict-origin"
    assert all(value not in response.data for value in (b"Private resident", b"9777001111", b"Private narrative",
                                                        b"Private house", b"Paused depot", b"closed-map"))
    assert len([r for r in rows if r["kind"]=="request"]) == 3
    assert len([r for r in rows if r["kind"]=="centre"]) == 2
    assert next(r for r in rows if r["title"]=="Hill depot")["summary"] == "Blankets, Food"
    assert len(entries(operations["admin"].get("/map/"))) == len(rows)
    district = auth.get("/map/?layer=request&district=Idukki")
    assert entries(district)[0]["point"] is None
    assert re.search(rb'Idukki</th>\s*<td>1</td><td>0</td><td>0</td>', district.data)
    critical = entries(auth.get("/map/?layer=request&priority=critical&district=Wayanad"))
    assert {r["url"] for r in critical} == {"/requests/assigned-map","/requests/unknown-map"}
    assert all(r["critical"] for r in critical)
    assert not entries(auth.get("/map/?layer=request&status=completed"))[0]["critical"]
    filtered = entries(auth.get("/map/?layer=centre&resource_type=blankets"))
    assert len(filtered)==1 and filtered[0]["summary"]=="Blankets"
    for query in ("district=Invalid","layer=bogus","priority=bogus","status=bogus","resource_type=bogus"):
        assert auth.get("/map/?"+query).status_code == 400
    own = entries(operations["volunteer"].get("/map/"))
    assert {r["kind"] for r in own} == {"request","volunteer"}
    assert [r["url"] for r in own if r["kind"]=="request"] == ["/requests/assigned-map"]
    assert len(own) == 2
    for role, expected in (("donor","Other depot"),("ngo","Hill depot")):
        client = operations[role]
        assert [r["title"] for r in entries(client.get("/map/"))] == [expected]
        assert client.get("/map/?layer=request").status_code == 400
        assert client.get("/map/matches/assigned-map").status_code == 403
    with app.app_context():
        db.session.scalar(db.select(VolunteerAssignment)).status = "cancelled"
        db.session.commit()
    assert not entries(operations["volunteer"].get("/map/?layer=request"))


def test_ranked_matching_map_and_missing_coordinates(operations):
    client = operations["authority"]
    path = "/map/matches/unknown-map"
    assert path.encode() in client.get("/volunteers/matches/unknown-map").data
    rows = entries(client.get(path))
    assert [r["title"] for r in rows] == ["Flood","1. Volunteer","2. Second"]
    assert "8.9 km" in rows[1]["summary"]
    assert rows[2]["point"] is None and "Distance unknown" in rows[2]["summary"]
    assert operations["volunteer"].get(path).status_code == 403
    assert client.get("/map/matches/does-not-exist").status_code == 404


@pytest.mark.parametrize(("lat","lon","valid"), [("","",True),("0","0",True),("11","",False),
    ("11","181",False),("NaN","76",False)])
def test_optional_voice_coordinates(app, lat, lon, valid):
    from io import BytesIO
    with app.test_request_context(method="POST", data={"latitude":lat,"longitude":lon,
                                                       "voice":(BytesIO(b"test"),"message.wav")}):
        assert VoiceReportForm().validate() == valid
