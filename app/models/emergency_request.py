"""Emergency request and request-audit database models."""

from __future__ import annotations

from datetime import datetime, timezone

from app.extensions import db


REQUEST_STATUSES = (
    "submitted", "priority_assigned", "under_verification", "verified", "assigned",
    "in_progress", "completed", "rejected",
)
PRIORITY_LEVELS = ("critical", "high", "medium", "low")
DUPLICATE_FLAG_STATUSES = ("pending", "confirmed", "dismissed")
STRUCTURED_FIELDS = (
    "affected_person_name contact_number disaster_type description district location_description "
    "people_affected children_count elderly_count has_medical_emergency people_trapped reported_severity "
    "required_assistance food_required water_required medical_required shelter_required rescue_required"
).split()


class EmergencyRequest(db.Model):
    """An emergency report, retained even when it requires later review."""

    __tablename__ = "emergency_requests"

    incident_id = db.Column(db.ForeignKey("disaster_incidents.id"), index=True)
    incident = db.relationship("DisasterIncident", back_populates="requests")
    id = db.Column(db.Integer, primary_key=True)
    request_code = db.Column(db.String(32), nullable=False, unique=True, index=True)
    client_request_id = db.Column(db.String(64), unique=True, index=True)
    voice_filename = db.Column(db.String(48))
    voice_only = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    duplicate_of_id = db.Column(db.ForeignKey("emergency_requests.id"), index=True)
    submitted_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    affected_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    affected_person_name = db.Column(db.String(120))
    contact_number = db.Column(db.String(20), index=True)
    disaster_type = db.Column(db.String(80), index=True)
    description = db.Column(db.Text)
    district = db.Column(db.String(80), index=True)
    location_description = db.Column(db.String(255))
    accessibility = db.Column(db.String(16), nullable=False, default="Unknown", server_default="Unknown")
    latitude = db.Column(db.Numeric(9, 6))
    longitude = db.Column(db.Numeric(9, 6))
    people_affected = db.Column(db.Integer, default=1, server_default="1")
    children_count = db.Column(db.Integer, default=0, server_default="0")
    elderly_count = db.Column(db.Integer, default=0, server_default="0")
    has_medical_emergency = db.Column(db.Boolean, default=False, server_default=db.false())
    people_trapped = db.Column(db.Boolean, default=False, server_default=db.false())
    # NULL means the count or breakdown was not collected on an older report.
    trapped_count = db.Column(db.Integer, db.CheckConstraint("trapped_count BETWEEN 0 AND people_affected", name="ck_trapped_count"))
    other_vulnerable_count = db.Column(db.Integer, db.CheckConstraint("other_vulnerable_count BETWEEN 0 AND people_affected", name="ck_other_vulnerable"))
    assistance_quantities = db.Column(db.JSON)
    reported_severity = db.Column(db.String(20))
    required_assistance = db.Column(db.Text)
    food_required = db.Column(db.Boolean, default=False, server_default=db.false())
    water_required = db.Column(db.Boolean, default=False, server_default=db.false())
    medical_required = db.Column(db.Boolean, default=False, server_default=db.false())
    shelter_required = db.Column(db.Boolean, default=False, server_default=db.false())
    rescue_required = db.Column(db.Boolean, default=False, server_default=db.false())
    image_filename = db.Column(db.String(255))
    status = db.Column(db.String(30), nullable=False, default="submitted", server_default="submitted", index=True)
    recommended_priority = db.Column(db.String(20), index=True)
    final_priority = db.Column(db.String(20), index=True)
    priority_source = db.Column(db.String(50))
    priority_overridden_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    priority_reviewed_at = db.Column(db.DateTime(timezone=True))
    submitted_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    submitted_by = db.relationship("User", foreign_keys=[submitted_by_id], back_populates="submitted_requests")
    affected_user = db.relationship("User", foreign_keys=[affected_user_id], back_populates="affected_requests")
    priority_overridden_by = db.relationship("User", foreign_keys=[priority_overridden_by_id])
    priority_reviews = db.relationship("PriorityReview", order_by="PriorityReview.id",
                                       cascade="all, delete-orphan")
    status_history = db.relationship("RequestStatusHistory", back_populates="request", cascade="all, delete-orphan")
    volunteer_assignments = db.relationship("VolunteerAssignment", back_populates="request", cascade="all, delete-orphan")
    resource_allocations = db.relationship("ResourceAllocation", back_populates="request", cascade="all, delete-orphan")
    duplicate_flags = db.relationship("DuplicateFlag", foreign_keys="DuplicateFlag.request_id", back_populates="request")

    __table_args__ = (
        db.CheckConstraint("(voice_only AND voice_filename IS NOT NULL) OR (NOT voice_only AND "
                           + " AND ".join(f"{field} IS NOT NULL" for field in STRUCTURED_FIELDS) + ")",
                           name="ck_requests_intake_details"),
        db.CheckConstraint("people_affected > 0", name="ck_requests_people_positive"),
        db.CheckConstraint("children_count >= 0", name="ck_requests_children_nonnegative"),
        db.CheckConstraint("elderly_count >= 0", name="ck_requests_elderly_nonnegative"),
        db.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_requests_latitude_range"),
        db.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_requests_longitude_range"),
        db.CheckConstraint(f"status IN {REQUEST_STATUSES}", name="ck_requests_valid_status"),
        db.CheckConstraint(f"recommended_priority IN {PRIORITY_LEVELS}", name="ck_requests_recommended_priority"),
        db.CheckConstraint(f"final_priority IN {PRIORITY_LEVELS}", name="ck_requests_final_priority"),
        db.Index("ix_requests_district_status", "district", "status"),
        db.Index("ix_requests_priority_status", "final_priority", "status"),
    )


class PriorityReview(db.Model):
    """Append one decision per human review, including later corrections."""

    __tablename__ = "priority_reviews"
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.ForeignKey("emergency_requests.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    reviewer_id = db.Column(db.ForeignKey("users.id"), nullable=False)
    priority = db.Column(db.String(20), nullable=False)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=False)
    reviewer = db.relationship("User")
    __table_args__ = (db.CheckConstraint(f"priority IN {PRIORITY_LEVELS}", name="ck_review_priority"),)


class RequestStatusHistory(db.Model):
    """Immutable lifecycle entry for an emergency request."""

    __tablename__ = "request_status_history"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("emergency_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_status = db.Column(db.String(30))
    new_status = db.Column(db.String(30), nullable=False)
    note = db.Column(db.Text)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    changed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    request = db.relationship("EmergencyRequest", back_populates="status_history")
    changed_by = db.relationship("User")

    __table_args__ = (
        db.CheckConstraint(f"new_status IN {REQUEST_STATUSES}", name="ck_history_valid_new_status"),
        db.CheckConstraint(f"previous_status IS NULL OR previous_status IN {REQUEST_STATUSES}", name="ck_history_valid_previous_status"),
    )


class DuplicateFlag(db.Model):
    """Potential duplicate relation awaiting an authority decision."""

    __tablename__ = "duplicate_flags"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("emergency_requests.id", ondelete="CASCADE"), index=True)
    possible_duplicate_id = db.Column(db.Integer, db.ForeignKey("emergency_requests.id", ondelete="CASCADE"), index=True)
    removed_request_code = db.Column(db.String(32))
    removed_earlier_code = db.Column(db.String(32))
    files_to_remove = db.Column(db.JSON)
    similarity_score = db.Column(db.Numeric(5, 4), nullable=False)
    similarity_reasons = db.Column(db.JSON, nullable=False, default=list)
    status = db.Column(db.String(20), nullable=False, default="pending", server_default="pending", index=True)
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    review_note = db.Column(db.Text)
    reviewed_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    request = db.relationship("EmergencyRequest", foreign_keys=[request_id], back_populates="duplicate_flags")
    possible_duplicate = db.relationship("EmergencyRequest", foreign_keys=[possible_duplicate_id])
    reviewed_by = db.relationship("User")

    __table_args__ = (
        db.CheckConstraint("request_id != possible_duplicate_id", name="ck_duplicate_different_requests"),
        db.CheckConstraint("similarity_score >= 0 AND similarity_score <= 1", name="ck_duplicate_score_range"),
        db.CheckConstraint(f"status IN {DUPLICATE_FLAG_STATUSES}", name="ck_duplicate_valid_status"),
        db.UniqueConstraint("request_id", "possible_duplicate_id", name="uq_duplicate_request_pair"),
    )
