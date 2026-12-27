"""Tests for role-based dashboard isolation."""

import pytest

from app.extensions import db
from app.models.user import Role, User


def _create_user(role: Role, suffix: str) -> User:
    user = User(
        full_name=f"Test {role.value}",
        email=f"{role.value}.{suffix}@example.com",
        phone=f"+91990000{suffix.zfill(4)}",
        role=role.value,
    )
    user.set_password("SafePassword123")
    db.session.add(user)
    db.session.commit()
    return user


@pytest.mark.parametrize(
    ("role", "suffix", "route", "expected_title"),
    [
        (Role.VOLUNTEER, "0002", "/dashboard/volunteer", b"Volunteer Dashboard"),
        (Role.NGO, "0003", "/dashboard/ngo", b"NGO Dashboard"),
        (Role.DONOR, "0004", "/dashboard/donor", b"Donor Dashboard"),
        (Role.AUTHORITY, "0005", "/dashboard/authority", b"Authority Dashboard"),
        (Role.ADMIN, "0006", "/dashboard/authority", b"Authority Dashboard"),
    ],
)
def test_each_role_reaches_only_its_dashboard(client, app, role, suffix, route, expected_title):
    with app.app_context():
        user = _create_user(role, suffix)
        email = user.email

    client.post("/auth/login", data={"email": email, "password": "SafePassword123"})
    allowed = client.get(route)
    assert allowed.status_code == 200
    assert expected_title in allowed.data
    opening = client.get("/", follow_redirects=True)
    assert opening.request.path == route
    assert opening.data.count(b'id="incident-map"') == 1

    forbidden = client.get("/dashboard/authority" if route != "/dashboard/authority" else "/dashboard/volunteer")
    assert forbidden.status_code == 403


def test_authority_admin_routes_are_not_exposed_to_affected_person(client, app):
    with app.app_context():
        user = _create_user(Role.AFFECTED_PERSON, "9999")
        email = user.email

    response = client.post("/auth/login", data={"email": email, "password": "SafePassword123"})
    assert b"Invalid email address or password" in response.data
    assert "/auth/login" in client.get("/dashboard/authority").location
    assert client.get("/dashboard/affected-person").location.endswith("/requests/new")


def test_existing_and_remembered_sessions_recheck_role(client, app):
    with app.app_context():
        user = _create_user(Role.VOLUNTEER, "1245")
        email, user_id = user.email, user.id
    client.post("/auth/login", data={"email": email, "password": "SafePassword123", "remember_me": "y"})
    assert client.get("/dashboard/volunteer").status_code == 200
    with app.app_context():
        db.session.get(User, user_id).role = Role.AFFECTED_PERSON.value
        db.session.commit()
    assert "/auth/login" in client.get("/dashboard/volunteer").location
    client.delete_cookie(app.config["SESSION_COOKIE_NAME"])
    assert "/auth/login" in client.get("/dashboard/volunteer").location
