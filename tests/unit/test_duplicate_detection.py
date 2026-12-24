"""Check text and contextual evidence independently of web permissions."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.ml.duplicate_service import clean, compare

NOW = datetime(2026, 12, 24, tzinfo=timezone.utc)


def report(**changes):
    fields = dict(description="Flood water entering the kitchen behind Kalpetta school",
                  location_description="Kalpetta school", district="Wayanad",
                  contact_number="+919876543210", latitude=11.60, longitude=76.10, submitted_at=NOW)
    return SimpleNamespace(**(fields | changes))


def test_nearby_similar_and_dissimilar_descriptions():
    near = report(description="Flood water entering kitchen behind Kalpetta school!",
                  longitude=76.101, contact_number="9999999999",
                  submitted_at=NOW.replace(tzinfo=None) - timedelta(hours=2))
    unrelated = report(description="Blankets needed in mountain relief camp")
    [(match, score, evidence)] = compare(report(), [near, unrelated])
    assert match is near and .61 <= score <= 1
    assert .4 < evidence["text_similarity"] < 1
    assert 0 < evidence["distance_km"] < 1 and evidence["hours_apart"] == 2
    assert not evidence["same_contact"]


@pytest.mark.parametrize("changes", [
    {"submitted_at": NOW - timedelta(hours=73)}, {"latitude": 13.0},
    {"latitude": None, "longitude": None, "location_description": "Bus station",
     "contact_number": "9999999999"}, {"description": "!!!"},
])
def test_weak_or_conflicting_evidence(changes):
    assert list(compare(report(), [report(**changes)])) == []


def test_missing_coordinates_and_unicode():
    description = "സ്കൂളിൽ വെള്ളം കയറി"
    assert clean(description) == description
    first = report(description=description, latitude=None, longitude=None)
    second = report(description=description + "!", contact_number="9876543210")
    [(_, _, evidence)] = compare(first, [second])
    assert evidence["distance_km"] is None and evidence["same_contact"]
    assert list(compare(report(description="..."), [second])) == []
