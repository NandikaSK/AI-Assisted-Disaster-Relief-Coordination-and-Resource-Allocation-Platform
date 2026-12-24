"""In-application notification model."""

from __future__ import annotations

from datetime import datetime, timezone

from app.extensions import db


class Notification(db.Model):
    """Role-scoped notification with optional links to operational records."""

    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    recipient_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    notification_type = db.Column(db.String(50), nullable=False, index=True)
    message = db.Column(db.String(500), nullable=False)
    request_id = db.Column(db.Integer, db.ForeignKey("emergency_requests.id", ondelete="SET NULL"), index=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey("volunteer_assignments.id", ondelete="SET NULL"), index=True)
    allocation_id = db.Column(db.Integer, db.ForeignKey("resource_allocations.id", ondelete="SET NULL"), index=True)
    is_read = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false(), index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    read_at = db.Column(db.DateTime(timezone=True))

    recipient = db.relationship("User", back_populates="notifications")
    request = db.relationship("EmergencyRequest")
    assignment = db.relationship("VolunteerAssignment")
    allocation = db.relationship("ResourceAllocation")

    __table_args__ = (
        db.Index("ix_notifications_recipient_unread", "recipient_id", "is_read", "created_at"),
    )
