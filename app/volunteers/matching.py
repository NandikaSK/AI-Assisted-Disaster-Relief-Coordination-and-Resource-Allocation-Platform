"""Deterministic, explainable scores for voluntary assistance categories."""

from dataclasses import dataclass

from flask import current_app
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import User, Volunteer, VolunteerAssignment
from app.services.geo import distance_km

ACTIVE = ("approved", "accepted", "in_progress")
MATCHABLE = ("submitted", "priority_assigned", "under_verification", "verified", "assigned", "in_progress")
SKILLS = {"food": "Supply distribution", "water": "Supply distribution", "medical": "First aid",
          "shelter": "Shelter support", "rescue": "Rescue support"}
GEAR = {"food": "Transport vehicle", "water": "Transport vehicle", "medical": "First aid kit",
        "shelter": "Shelter kit", "rescue": "Rescue kit"}


STAFF = {
    "Trained rescue personnel": "Rescue support", "Medical professionals": "Medical professional",
    "First-aid volunteers": "First aid", "Food distribution volunteers": "Supply distribution",
    "Transportation volunteers": "Transportation", "Logistics volunteers": "Logistics",
    "Relief camp volunteers": "Shelter support", "General support volunteers": "General support",
}

PROFILE_SKILLS = {**SKILLS, **{k: v for k, v in STAFF.items() if v not in SKILLS.values()}}


@dataclass
class Match:
    volunteer: Volunteer
    score: float
    reasons: list[str]
    distance: float | None = None


def supported_categories(skills, categories):
    """Categories the volunteer both offers and has a compatible skill for."""
    return {key for key in categories if PROFILE_SKILLS.get(key) in skills}


def proximity_points(origin, volunteer):
    distance = distance_km(origin, volunteer)
    return distance, max(0, 1 - distance / 50) if distance is not None else 0


def score(report, volunteer, active_count, weights):
    if not volunteer.is_available or active_count >= volunteer.workload_limit:
        return None
    needs = {key for key in SKILLS if getattr(report, key + "_required")}
    compatible = needs & supported_categories(volunteer.skills, volunteer.assistance_categories)
    if not compatible or ("rescue" in needs and "rescue" not in compatible):
        return None
    distance, proximity = proximity_points(report, volunteer)
    distance_note = "Coordinates unavailable" if distance is None else f"{distance:.1f} km straight-line distance"
    gear = set(volunteer.equipment)
    if volunteer.vehicle_information:
        gear.add("Transport vehicle")
    equipped = {key for key in compatible if GEAR[key] in gear}
    components = {
        "distance": (proximity, distance_note),
        "skills": (len(compatible) / len(needs), "Skills and categories: " + ", ".join(sorted(compatible))),
        "availability": (1, "Available"),
        "equipment": (len(equipped) / len(needs), "Equipment for: " + (", ".join(sorted(equipped)) or "none")),
        "workload": (1 - active_count / volunteer.workload_limit,
                     f"{active_count} of {volunteer.workload_limit} assignment slots occupied"),
    }
    total = 0
    reasons = []
    for key, (fraction, reason) in components.items():
        points = fraction * weights[key]
        total += points
        reasons.append(f"{reason} ({points:.1f}/{weights[key]:g} points)")
    return Match(volunteer, round(total, 3), reasons, distance)


def active_workload():
    from app.models.incident import IncidentDuty

    def count(model):
        return (db.select(db.func.count(model.id))
                .where(model.volunteer_id == Volunteer.id, model.status.in_(ACTIVE))
                .correlate(Volunteer).scalar_subquery())
    return count(VolunteerAssignment) + count(IncidentDuty)


def ranked_matches(report, volunteer_id=None):
    if report.status not in MATCHABLE or report.duplicate_of_id is not None:
        return []
    assignment = VolunteerAssignment
    workload = active_workload()
    considered = db.select(assignment.id).where(assignment.request_id == report.id,
                                                 assignment.volunteer_id == Volunteer.id).exists()
    query = (db.select(Volunteer, workload).join(Volunteer.user).options(joinedload(Volunteer.user))
             .where(User.role == "volunteer", User.is_active.is_(True), Volunteer.is_available.is_(True),
                    workload < Volunteer.workload_limit, ~considered))
    if volunteer_id is not None:
        query = query.where(Volunteer.id == volunteer_id)
    matches = []
    for volunteer, active_count in db.session.execute(query):
        match = score(report, volunteer, active_count, current_app.config["MATCH_WEIGHTS"])
        if match:
            matches.append(match)
    return sorted(matches, key=lambda m: (-m.score, m.volunteer.id))
