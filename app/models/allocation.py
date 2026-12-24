"""Resource allocation model."""

from __future__ import annotations

from datetime import datetime, timezone

from app.extensions import db


ALLOCATION_STATUSES = ("recommended", "reserved", "confirmed", "cancelled", "fulfilled")


class ResourceAllocation(db.Model):
    """A resource allocation proposal or confirmed stock movement."""

    __tablename__ = "resource_allocations"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("emergency_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    resource_id = db.Column(db.Integer, db.ForeignKey("resources.id"), nullable=False, index=True)
    requested_quantity = db.Column(db.Numeric(12, 2), nullable=False)
    allocated_quantity = db.Column(db.Numeric(12, 2), nullable=False)
    recommendation_score = db.Column(db.Numeric(6, 3))
    status = db.Column(db.String(20), nullable=False, default="recommended", server_default="recommended", index=True)
    confirmed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    confirmed_at = db.Column(db.DateTime(timezone=True))
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    request = db.relationship("EmergencyRequest", back_populates="resource_allocations")
    resource = db.relationship("Resource", back_populates="allocations")
    confirmed_by = db.relationship("User", foreign_keys=[confirmed_by_id])

    __table_args__ = (
        db.CheckConstraint("requested_quantity > 0", name="ck_allocations_requested_positive"),
        db.CheckConstraint("allocated_quantity > 0", name="ck_allocations_allocated_positive"),
        db.CheckConstraint("recommendation_score IS NULL OR recommendation_score >= 0", name="ck_allocations_score_nonnegative"),
        db.CheckConstraint(f"status IN {ALLOCATION_STATUSES}", name="ck_allocations_valid_status"),
        db.UniqueConstraint("request_id", "resource_id", name="uq_allocation_request_resource"),
        db.Index("ix_allocations_request_status", "request_id", "status"),
    )
