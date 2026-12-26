"""Volunteer assignment model."""

from __future__ import annotations

from datetime import datetime, timezone

from app.extensions import db


ASSIGNMENT_STATUSES = ("recommended", "approved", "accepted", "declined", "in_progress", "completed", "cancelled")


class VolunteerAssignment(db.Model):
    """A proposed or confirmed volunteer assignment for a request."""

    __tablename__ = "volunteer_assignments"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("emergency_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    volunteer_id = db.Column(db.Integer, db.ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False, index=True)
    recommendation_score = db.Column(db.Numeric(6, 3))
    recommendation_reasons = db.Column(db.JSON, nullable=False, default=list)
    status = db.Column(db.String(20), nullable=False, default="recommended", server_default="recommended", index=True)
    approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    approved_at = db.Column(db.DateTime(timezone=True))
    accepted_at = db.Column(db.DateTime(timezone=True))
    progress_note = db.Column(db.Text)
    completed_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    request = db.relationship("EmergencyRequest", back_populates="volunteer_assignments")
    volunteer = db.relationship("Volunteer", back_populates="assignments")
    approved_by = db.relationship("User", foreign_keys=[approved_by_id])
    events = db.relationship("AssignmentEvent", order_by="AssignmentEvent.id", cascade="all, delete-orphan")

    __table_args__ = (
        db.CheckConstraint("recommendation_score IS NULL OR recommendation_score >= 0", name="ck_assignments_score_nonnegative"),
        db.CheckConstraint(f"status IN {ASSIGNMENT_STATUSES}", name="ck_assignments_valid_status"),
        db.UniqueConstraint("request_id", "volunteer_id", name="uq_assignment_request_volunteer"),
        db.Index("ix_assignments_volunteer_status", "volunteer_id", "status"),
        {"sqlite_autoincrement": True},
    )


class AssignmentEvent(db.Model):
    """Record decisions and field updates without overwriting earlier notes."""
    __tablename__ = "assignment_events"
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.ForeignKey("volunteer_assignments.id", ondelete="CASCADE"),
                              nullable=False, index=True)
    actor_id = db.Column(db.ForeignKey("users.id"))
    status = db.Column(db.String(20), nullable=False)
    note = db.Column(db.String(1000))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    actor = db.relationship("User")
