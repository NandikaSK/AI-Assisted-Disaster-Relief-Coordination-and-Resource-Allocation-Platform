"""User identity and role definitions."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


class Role(StrEnum):
    """Roles used for authorization throughout the platform."""

    AFFECTED_PERSON = "affected_person"
    VOLUNTEER = "volunteer"
    NGO = "ngo"
    DONOR = "donor"
    AUTHORITY = "authority"
    ADMIN = "admin"


ROLE_VALUES = tuple(role.value for role in Role)
REGISTRATION_ROLES = (Role.VOLUNTEER, Role.NGO, Role.DONOR)
LOGIN_ROLES = (*REGISTRATION_ROLES, Role.AUTHORITY, Role.ADMIN)


class User(UserMixin, db.Model):
    """Authenticated platform user with one operational role."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    phone = db.Column(db.String(20), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), nullable=False, index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    volunteer_profile = db.relationship(
        "Volunteer", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    ngo_profile = db.relationship(
        "NGO", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    donor_profile = db.relationship(
        "Donor", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    submitted_requests = db.relationship(
        "EmergencyRequest",
        back_populates="submitted_by",
        foreign_keys="EmergencyRequest.submitted_by_id",
    )
    affected_requests = db.relationship(
        "EmergencyRequest",
        back_populates="affected_user",
        foreign_keys="EmergencyRequest.affected_user_id",
    )
    notifications = db.relationship(
        "Notification", back_populates="recipient", cascade="all, delete-orphan"
    )

    __table_args__ = (
        db.CheckConstraint(f"role IN {ROLE_VALUES}", name="ck_users_valid_role"),
    )

    def set_password(self, password: str) -> None:
        """Hash and store a password without retaining plain text."""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Validate a candidate password against its stored hash."""
        return check_password_hash(self.password_hash, password)

    def has_role(self, *roles: Role | str) -> bool:
        """Return whether the user belongs to one of the supplied roles."""
        accepted_roles = {role.value if isinstance(role, Role) else role for role in roles}
        return self.role in accepted_roles

    @property
    def can_sign_in(self) -> bool:
        return self.is_active and self.role in LOGIN_ROLES

    def __repr__(self) -> str:
        return f"<User id={self.id} role={self.role!r}>"
