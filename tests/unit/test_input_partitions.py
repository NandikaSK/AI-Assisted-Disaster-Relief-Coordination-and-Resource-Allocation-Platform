"""Exercise numeric, Unicode, calendar and missing-value partitions on the actual forms."""
import pytest
from werkzeug.datastructures import MultiDict

from app.incidents.forms import IncidentForm
from app.requests.forms import RequestForm
from app.resources.forms import StockForm
from tests.integration.test_incidents import incident_fields
from tests.integration.test_requests import payload
from tests.integration.test_resources import stock_fields


@pytest.mark.parametrize(("change", "valid"), [
    ({"affected_person_name":"കേരളം & O'Brien"}, True),
    ({"affected_person_name":" "}, False), ({"affected_person_name":"a"*121}, False),
    ({"children_count":"2147483648"}, False), ({"people_affected":"-1"}, False),
    ({"people_affected":"many"}, False), ({"latitude":"NaN"}, False),
    ({"latitude":90,"longitude":-180}, True), ({"longitude":181}, False),
])
def test_intake_partitions(app, change, valid):
    with app.test_request_context(method="POST"):
        fields = MultiDict((key, str(value)) for key, value in payload(**change).items())
        form = RequestForm(fields)
        assert form.validate() == valid, form.errors


@pytest.mark.parametrize("value", ["not a date", "2099-01-01T00:00", "2026-02-30T11:00", ""])
def test_invalid_report_time(app, value):
    with app.test_request_context(method="POST"):
        form = IncidentForm(MultiDict(incident_fields(reported_at=value)))
        assert not form.validate() and form.reported_at.errors


@pytest.mark.parametrize(("value", "valid"), [
    ("", False), ("0", True), ("-1", False), ("Infinity", False), ("12.001", False),
    ("9999999999.99", True), ("10000000000", False),
])
def test_stock_decimal_boundaries(app, value, valid):
    with app.test_request_context(method="POST"):
        assert StockForm(MultiDict(stock_fields(resource_type="drinking_water", quantity=value))).validate() == valid
