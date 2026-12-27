"""Import all database models so Flask-Migrate can discover metadata."""

from app.models.allocation import ResourceAllocation
from app.models.assignment import VolunteerAssignment
from app.models.emergency_request import DuplicateFlag, EmergencyRequest, RequestStatusHistory
from .incident import DisasterIncident, IncidentDuty, IncidentNeed, IncidentPledge, IncidentUpdate
from app.models.notification import Notification
from app.models.organization import Donor, NGO
from app.models.resource import Resource
from app.models.sync_receipt import SyncReceipt
from app.models.user import Role, User
from app.models.volunteer import Volunteer

__all__ = [
    "DisasterIncident", "IncidentDuty", "IncidentNeed", "IncidentPledge", "IncidentUpdate",
    "Donor", "DuplicateFlag", "EmergencyRequest", "NGO", "Notification", "RequestStatusHistory",
    "Resource", "ResourceAllocation", "Role", "SyncReceipt", "User", "Volunteer", "VolunteerAssignment",
]
