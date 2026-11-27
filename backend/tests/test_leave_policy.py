"""Fixed leave allowance: 12 casual and 12 sick a year, pro rata for joiners."""
from datetime import date

import pytest

from app.services.leave_policy import entitlement


@pytest.mark.parametrize("joined, days", [
    (date(2026, 1, 1), 12), (date(2026, 1, 20), 11.5), (date(2026, 6, 1), 7), (date(2026, 6, 15), 7),
    (date(2026, 6, 16), 6.5), (date(2026, 12, 15), 1), (date(2026, 12, 16), 0.5), (date(2025, 6, 20), 12),
])
def test_entitlement(joined, days):
    assert entitlement(joined, 2026) == {"casual": days, "sick": days}
