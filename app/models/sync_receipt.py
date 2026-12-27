"""Durable idempotency record, including after confirmed duplicate removal."""

from app.extensions import db


class SyncReceipt(db.Model):
    __tablename__ = "sync_receipts"

    client_id = db.Column(db.String(36), primary_key=True)
    payload_digest = db.Column(db.String(64), nullable=False)
    request_id = db.Column(db.ForeignKey("emergency_requests.id", ondelete="SET NULL"), unique=True)
    request = db.relationship("EmergencyRequest")
