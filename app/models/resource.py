"""Relief-resource inventory model."""

from __future__ import annotations

from datetime import datetime, timezone

from app.extensions import db


RESOURCE_TYPES = (
    "food", "drinking_water", "medicines", "blankets", "clothes",
    "rescue_equipment", "shelter_materials", "transportation", "first_aid", "hygiene", "baby_supplies", "sanitary", "other",
)
RESOURCE_STATUSES = ("available", "low_stock", "unavailable", "inactive")


class Resource(db.Model):
    """Inventory item made available by an approved contributor or NGO."""

    __tablename__ = "resources"

    id = db.Column(db.Integer, primary_key=True)
    resource_code = db.Column(db.String(32), nullable=False, unique=True, index=True)
    resource_type = db.Column(db.String(40), nullable=False, index=True)
    quantity = db.Column(db.Numeric(12, 2), nullable=False)
    available_quantity = db.Column(db.Numeric(12, 2), nullable=False)
    unit = db.Column(db.String(30), nullable=False)
    specification = db.Column(db.String(160), nullable=False, default="", server_default="")
    low_stock_threshold = db.Column(db.Numeric(12, 2), db.CheckConstraint("low_stock_threshold >= 0",
                                    name="ck_resources_threshold"), nullable=False, default=5, server_default="5")
    version = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    storage_location = db.Column(db.String(255), nullable=False)
    district = db.Column(db.String(80), nullable=False, index=True)
    latitude = db.Column(db.Numeric(9, 6))
    longitude = db.Column(db.Numeric(9, 6))
    contributor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    ngo_id = db.Column(db.Integer, db.ForeignKey("ngos.id"), index=True)
    availability_status = db.Column(db.String(20), nullable=False, default="available", server_default="available", index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    contributor = db.relationship("User", foreign_keys=[contributor_id])
    ngo = db.relationship("NGO", back_populates="resources")
    allocations = db.relationship("ResourceAllocation", back_populates="resource", cascade="all, delete-orphan")

    __table_args__ = (
        db.CheckConstraint(f"resource_type IN {RESOURCE_TYPES}", name="ck_resources_valid_type"),
        db.CheckConstraint("quantity >= 0", name="ck_resources_quantity_nonnegative"),
        db.CheckConstraint("available_quantity >= 0", name="ck_resources_available_nonnegative"),
        db.CheckConstraint("available_quantity <= quantity", name="ck_resources_available_lte_total"),
        db.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_resources_latitude_range"),
        db.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_resources_longitude_range"),
        db.CheckConstraint(f"availability_status IN {RESOURCE_STATUSES}", name="ck_resources_valid_status"),
        db.Index("ix_resources_district_type_status", "district", "resource_type", "availability_status"),
    )
