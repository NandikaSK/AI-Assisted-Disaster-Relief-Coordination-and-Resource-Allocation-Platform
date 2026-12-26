"""Record operational state changes while the caller holds the dispatch lock."""

from app.extensions import db
from app.models import RequestStatusHistory, ResourceAllocation
from app.models.allocation import COMMITTED
from app.services.notifications import notify


def has_allocated_resources(report):
    return db.session.scalar(db.select(ResourceAllocation.id).where(
        ResourceAllocation.request_id == report.id, ResourceAllocation.status.in_(COMMITTED)).limit(1)) is not None


def set_request_state(report, target, actor, note):
    previous = report.status
    report.status_history.append(RequestStatusHistory(previous_status=previous, new_status=target,
        changed_by_id=actor.id if actor else None, note=note))
    report.status = target
    kind = "verification" if previous == "under_verification" and target in ("verified", "rejected") else "request_status"
    notify(kind, f"Request status changed to {target.replace('_', ' ')}.", report=report,
           reviewers=True, participants=True)
