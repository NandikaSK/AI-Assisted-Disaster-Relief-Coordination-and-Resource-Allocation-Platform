"""NGO and donor profile models."""

from __future__ import annotations

from datetime import datetime, timezone

from app.extensions import db


class NGO(db.Model):
    """Organization profile for NGO users who manage relief stock."""

    __tablename__ = "ngos"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    organization_name = db.Column(db.String(180), nullable=False, unique=True, index=True)
    registration_number = db.Column(db.String(80), unique=True)
    district = db.Column(db.String(80), nullable=False, index=True)
    address = db.Column(db.String(255))
    latitude = db.Column(db.Numeric(9, 6))
    longitude = db.Column(db.Numeric(9, 6))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    user = db.relationship("User", back_populates="ngo_profile")
    resources = db.relationship("Resource", back_populates="ngo")

    __table_args__ = (
        db.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_ngos_latitude_range"),
        db.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_ngos_longitude_range"),
    )


class Donor(db.Model):
    """Profile for a donor account and its later contribution history."""

    __tablename__ = "donors"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    donor_type = db.Column(db.String(30), nullable=False, default="individual", server_default="individual")
    organization_name = db.Column(db.String(180))
    district = db.Column(db.String(80), index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    user = db.relationship("User", back_populates="donor_profile")

    __table_args__ = (
        db.CheckConstraint("donor_type IN ('individual', 'organization')", name="ck_donors_valid_type"),
    )
