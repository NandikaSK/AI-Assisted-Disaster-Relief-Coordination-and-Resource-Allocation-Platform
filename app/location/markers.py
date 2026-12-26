"""Shared display fields for operational map markers."""

from flask import url_for

from app.volunteers.matching import MATCHABLE


def point(record):
    if record.latitude is None or record.longitude is None:
        return None
    return (float(record.latitude), float(record.longitude))


def request_entry(report, reviewer):
    priority = report.final_priority or (report.recommended_priority if reviewer else None)
    priority_label = (priority or "Unreviewed").title()
    if priority:
        priority_label += " (approved)" if report.final_priority else " (recommended)"
    return dict(kind="request", title=report.disaster_type or "Voice-only report",
                district=report.district or "Unspecified", point=point(report),
                summary=f"{report.status.replace('_', ' ').title()} · {priority_label}",
                critical=priority == "critical" and report.status in MATCHABLE,
                url=url_for("requests.detail", code=report.request_code))
