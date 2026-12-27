"""Integration tests for registration, login, logout, and session protection."""

from app.extensions import db
from app.models.user import Role, User


def _registration_data(**overrides):
    data = {
        "full_name": "Anjali Nair",
        "email": "anjali@example.com",
        "phone": "+919876543210",
        "role": Role.DONOR.value,
        "password": "SafePassword123",
        "confirm_password": "SafePassword123",
    }
    data.update(overrides)
    return data


def test_registration_hashes_password_and_creates_user(client, app):
    response = client.post("/auth/register", data=_registration_data(), follow_redirects=True)

    assert response.status_code == 200
    assert b"account has been created" in response.data
    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.email == "anjali@example.com"))
        assert user is not None
        assert user.password_hash != "SafePassword123"
        assert user.check_password("SafePassword123")
        assert user.role == Role.DONOR.value


def test_registration_rejects_duplicate_email(client):
    client.post("/auth/register", data=_registration_data())
    response = client.post(
        "/auth/register",
        data=_registration_data(phone="+919876543211"),
        follow_redirects=True,
    )

    assert b"account with that email address already exists" in response.data


def test_registration_validates_trimmed_name_and_contact(client, app):
    for fields in ({"full_name": " A "}, {"phone": "()-()-()"}):
        assert client.post("/auth/register", data=_registration_data(**fields)).status_code == 200
    with app.app_context():
        assert db.session.scalar(db.select(User)) is None


def test_login_logout_and_protected_dashboard(client, app):
    client.post("/auth/register", data=_registration_data(role=Role.VOLUNTEER.value))

    unauthenticated = client.get("/dashboard/volunteer")
    assert unauthenticated.status_code == 302
    assert "/auth/login" in unauthenticated.headers["Location"]

    login_response = client.post(
        "/auth/login",
        data={"email": "ANJALI@EXAMPLE.COM", "password": "SafePassword123"},
        follow_redirects=True,
    )
    assert login_response.status_code == 200
    assert b"Volunteer Dashboard" in login_response.data

    logout_response = client.post("/auth/logout", follow_redirects=True)
    assert logout_response.status_code == 200
    assert b"You have been signed out" in logout_response.data


def test_public_registration_cannot_create_authority_account(client):
    response = client.post(
        "/auth/register",
        data=_registration_data(role=Role.AUTHORITY.value),
        follow_redirects=True,
    )

    assert b"Not a valid choice" in response.data


def test_csrf_rejects_unprotected_registration(app):
    app.config["WTF_CSRF_ENABLED"] = True
    response = app.test_client().post("/auth/register", data=_registration_data())
    assert response.status_code == 400


def test_public_form_rejects_affected_person_accounts(client, app):
    assert b'value="affected_person"' not in client.get("/auth/register").data
    response = client.post("/auth/register", data=_registration_data(role="affected_person"))
    assert b"Not a valid choice" in response.data
    with app.app_context():
        assert db.session.scalar(db.select(User)) is None


def test_cli_still_provisions_authorities(app):
    result = app.test_cli_runner().invoke(args=["create-authority", "--name", "District Office",
        "--email", "office@example.com", "--phone", "9876543211", "--password", "ExamplePassword123"])
    assert result.exit_code == 0, result.output
    with app.app_context():
        assert db.session.scalar(db.select(User)).role == "authority"


def test_login_rejects_external_redirect(client):
    client.post("/auth/register", data=_registration_data())
    response = client.post("/auth/login?next=/%5C%5Cevil.example", data={
        "email": "anjali@example.com", "password": "SafePassword123"
    })
    assert response.headers["Location"] == "/dashboard/"


def test_sign_in_window_and_recovery(app, client, monkeypatch):
    from app.auth.throttle import LoginWindows

    monkeypatch.setattr("app.auth.throttle.monotonic", lambda: 10)
    app.extensions["login_windows"] = LoginWindows(limit=1, seconds=60)
    data = {"email":"qa@example.org", "password":"FictionalPassword123"}
    assert client.post("/auth/login", data=data).status_code == 200
    blocked = client.post("/auth/login", data=data)
    assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "60"
    assert client.post("/auth/login", data=data | {"email":"other@example.org"}).status_code == 200
    monkeypatch.setattr("app.auth.throttle.monotonic", lambda: 71)
    assert client.post("/auth/login", data=data).status_code == 200
