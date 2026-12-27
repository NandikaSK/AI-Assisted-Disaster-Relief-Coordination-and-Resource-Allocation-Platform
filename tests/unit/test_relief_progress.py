"""A rounded percentage must not announce completion while supplies are outstanding."""
from decimal import Decimal

import pytest

from app.incidents.summary import Supply


@pytest.mark.parametrize(("required", "delivered", "expected"), [
    ("0", "0", 0), ("1000", "999", 99), ("1000", "1000", 100), ("1000", "1001", 100),
])
def test_fulfilment_boundary(required, delivered, expected):
    row = Supply("food", "", "high", None, required=Decimal(required), delivered=Decimal(delivered))
    assert row.percent == expected
