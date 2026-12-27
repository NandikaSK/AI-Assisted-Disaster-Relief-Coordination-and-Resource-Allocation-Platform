from types import SimpleNamespace

import pytest

from app.services.geo import distance_km
from app.volunteers.matching import score


def test_distance_weights_partial_coverage_and_capacity(app):
    weights = app.config["MATCH_WEIGHTS"]
    report = SimpleNamespace(latitude=0, longitude=0, food_required=True, rescue_required=False,
                             water_required=False, medical_required=False, shelter_required=False)
    volunteer = SimpleNamespace(latitude=0, longitude=0, assistance_categories=["food"],
        skills=["Supply distribution"], equipment=[], vehicle_information="Van",
        is_available=True, workload_limit=2)
    assert score(report, volunteer, 0, weights).score == 100
    assert score(report, volunteer, 1, weights).score == 95
    assert score(report, volunteer, 2, weights) is None
    volunteer.longitude = 1
    assert distance_km(report, volunteer) == pytest.approx(111.195, abs=.001)
    assert score(report, volunteer, 0, weights).score == 70
    volunteer.latitude = None
    assert "Coordinates unavailable" in score(report, volunteer, 0, weights).reasons[0]
    volunteer.vehicle_information = None
    assert score(report, volunteer, 0, weights).score == 60
    report.medical_required = True
    assert score(report, volunteer, 0, weights).score == 45
    other_weights = dict(distance=0, skills=100, equipment=0, workload=0, availability=0)
    assert score(report, volunteer, 0, other_weights).score == 50
    report.rescue_required = True
    assert score(report, volunteer, 0, weights) is None
    report.rescue_required = False
    volunteer.is_available = False
    assert score(report, volunteer, 0, weights) is None
    volunteer.is_available = True
    volunteer.skills = ["Shelter support"]
    assert score(report, volunteer, 0, weights) is None
