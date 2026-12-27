"""Incident records and attributed, cumulative impact assessments."""

from datetime import datetime, timezone

from app.extensions import db


def now():
    return datetime.now(timezone.utc)


class DisasterIncident(db.Model):
    __tablename__ = "disaster_incidents"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), nullable=False)
    disaster_type = db.Column(db.String(60), nullable=False)
    district = db.Column(db.String(80), nullable=False, index=True)
    location = db.Column(db.String(160), nullable=False)
    latitude = db.Column(db.Numeric(9, 6))
    longitude = db.Column(db.Numeric(9, 6))
    description = db.Column(db.Text, nullable=False)
    situation = db.Column(db.Text, nullable=False)
    accessibility = db.Column(db.String(180), nullable=False)
    reported_at = db.Column(db.DateTime(timezone=True), nullable=False)
    severity = db.Column(db.String(12), nullable=False)
    verified = db.Column(db.Boolean, nullable=False, default=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="active")
    authority_id = db.Column(db.ForeignKey("users.id"), nullable=False)
    verified_by_id = db.Column(db.ForeignKey("users.id"))
    verified_at = db.Column(db.DateTime(timezone=True))
    source = db.Column(db.String(200), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now, onupdate=now)
    requests = db.relationship("EmergencyRequest", back_populates="incident")
    authority = db.relationship("User", foreign_keys=[authority_id])
    __table_args__ = (
        db.CheckConstraint("severity IN ('critical','high','medium','low')"),
        db.CheckConstraint("status IN ('active','monitoring','resolved')"),
        db.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)"
        ),
    )


class IncidentUpdate(db.Model):
    """Public-safe operations log. Impact entries contain a full snapshot with nullable counts."""

    __tablename__ = "incident_updates"
    id = db.Column(db.Integer, primary_key=True)
    incident_id = db.Column(db.ForeignKey("disaster_incidents.id"), nullable=False, index=True)
    actor_id = db.Column(db.ForeignKey("users.id"), nullable=False)
    message = db.Column(db.String(180), nullable=False)
    impact = db.Column(db.JSON(none_as_null=True))
    confidence = db.Column(db.String(12))
    source = db.Column(db.String(200))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now)


class IncidentNeed(db.Model):
    """Additional incident-wide stock demand or staffing requirement."""

    __tablename__ = "incident_needs"
    id = db.Column(db.Integer, primary_key=True)
    incident_id = db.Column(db.ForeignKey("disaster_incidents.id"), nullable=False, index=True)
    request_code = db.Column(db.String(32), nullable=False, default="", server_default="")
    kind = db.Column(db.String(12), nullable=False)
    category = db.Column(db.String(60), nullable=False)
    specification = db.Column(db.String(160), nullable=False, default="")
    quantity = db.Column(db.Numeric(12, 2), nullable=False)
    urgency = db.Column(db.String(12), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now, onupdate=now)
    __table_args__ = (
        db.UniqueConstraint("incident_id", "kind", "category", "specification", "request_code"),
        db.CheckConstraint("quantity >= 0"),
    )


class IncidentPledge(db.Model):
    __tablename__ = "incident_pledges"
    id = db.Column(db.Integer, primary_key=True)
    need_id = db.Column(db.ForeignKey("incident_needs.id"), nullable=False, index=True)
    allocation_id = db.Column(db.ForeignKey("resource_allocations.id", ondelete="SET NULL"), index=True)
    stock_id = db.Column(db.ForeignKey("resources.id"), nullable=False)
    owner_id = db.Column(db.ForeignKey("users.id"), nullable=False, index=True)
    submission_key = db.Column(db.String(32), unique=True, nullable=False)
    quantity = db.Column(db.Numeric(12, 2), nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pledged")
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now, onupdate=now)
    stock = db.relationship("Resource")
    need = db.relationship("IncidentNeed")
    __table_args__ = (
        db.CheckConstraint("quantity > 0"),
        db.CheckConstraint("status IN ('pledged','allocated','delivered','declined')"),
    )


class IncidentDuty(db.Model):
    __tablename__ = "incident_duties"
    id = db.Column(db.Integer, primary_key=True)
    need_id = db.Column(db.ForeignKey("incident_needs.id"), nullable=False, index=True)
    volunteer_id = db.Column(db.ForeignKey("volunteers.id"), nullable=False, index=True)
    status = db.Column(db.String(16), nullable=False, default="interested")
    approved_by_id = db.Column(db.ForeignKey("users.id"))
    qualification_evidence = db.Column(db.String(200))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now, onupdate=now)
    volunteer = db.relationship("Volunteer")
    need = db.relationship("IncidentNeed")
    __table_args__ = (
        db.UniqueConstraint("need_id", "volunteer_id"),
        db.CheckConstraint(
            "status IN ('interested','approved','accepted','declined','in_progress','completed','cancelled')"
        ),
    )
