"""Volunteer profile model."""

from __future__ import annotations

from datetime import datetime, timezone

from app.extensions import db


class Volunteer(db.Model):
    """Operational profile for a user registered as a volunteer."""

    __tablename__ = "volunteers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    district = db.Column(db.String(80), index=True)
    location_description = db.Column(db.String(255))
    latitude = db.Column(db.Numeric(9, 6))
    longitude = db.Column(db.Numeric(9, 6))
    skills = db.Column(db.JSON, nullable=False, default=list)
    experience_years = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    is_available = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false(), index=True)
    vehicle_information = db.Column(db.String(255))
    equipment = db.Column(db.JSON, nullable=False, default=list)
    assistance_categories = db.Column(db.JSON, nullable=False, default=list)
    workload_limit = db.Column(db.Integer, nullable=False, default=3, server_default="3")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    user = db.relationship("User", back_populates="volunteer_profile")
    assignments = db.relationship("VolunteerAssignment", back_populates="volunteer", cascade="all, delete-orphan")

    __table_args__ = (
        db.CheckConstraint("experience_years >= 0", name="ck_volunteers_experience_nonnegative"),
        db.CheckConstraint("workload_limit > 0", name="ck_volunteers_workload_positive"),
        db.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_volunteers_latitude_range"),
        db.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_volunteers_longitude_range"),
        db.Index("ix_volunteers_district_available", "district", "is_available"),
    )
