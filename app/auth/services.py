"""Account creation and authentication services."""

from __future__ import annotations

from sqlalchemy import select

from app.extensions import db
from app.models import Role, User, Volunteer
from app.models.user import REGISTRATION_ROLES


def normalize_email(email: str) -> str:
    """Return the canonical email representation used for uniqueness checks."""
    return email.strip().lower()


def normalize_phone(phone: str) -> str:
    """Normalize presentation whitespace while preserving an international prefix."""
    return "".join(phone.split())


def find_user_by_email(email: str) -> User | None:
    """Retrieve a user by canonical email address."""
    return db.session.scalar(select(User).where(User.email == normalize_email(email)))


def register_user(*, full_name: str, email: str, phone: str, password: str, role: str) -> User:
    """Create a public account after enforcing unique email and phone details."""
    if role not in REGISTRATION_ROLES:
        raise ValueError("Choose a volunteer, NGO or donor account.")
    normalized_email = normalize_email(email)
    normalized_phone = normalize_phone(phone)
    if db.session.scalar(select(User.id).where(User.email == normalized_email)) is not None:
        raise ValueError("An account with that email address already exists.")
    if db.session.scalar(select(User.id).where(User.phone == normalized_phone)) is not None:
        raise ValueError("An account with that contact number already exists.")

    user = User(
        full_name=full_name.strip(),
        email=normalized_email,
        phone=normalized_phone,
        role=role,
    )
    user.set_password(password)
    if role == Role.VOLUNTEER:
        user.volunteer_profile = Volunteer()
    db.session.add(user)
    db.session.commit()
    return user
