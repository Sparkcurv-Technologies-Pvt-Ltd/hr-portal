"""Fixed leave allowance: 12 earned leave per work year, 12 sick a year (pro rata for joiners)."""
from datetime import date

import pytest

from app.services.el_encashment import amount_for, excess_days
from app.services.leave_policy import anniversaries, credited, entitlement


@pytest.mark.parametrize("joined, days", [
    (date(2026, 1, 1), 12), (date(2026, 1, 20), 11.5), (date(2026, 6, 1), 7), (date(2026, 6, 15), 7),
    (date(2026, 6, 16), 6.5), (date(2026, 12, 15), 1), (date(2026, 12, 16), 0.5), (date(2025, 6, 20), 12),
])
def test_entitlement(joined, days):
    assert entitlement(joined, 2026) == {"earned": 12, "sick": days}


def test_earned_leave_comes_on_each_anniversary():
    joined = date(2024, 3, 10)
    assert anniversaries(joined, date(2026, 12, 7), date(2027, 3, 9)) == 0
    assert anniversaries(joined, date(2026, 12, 7), date(2027, 3, 10)) == 1
    assert anniversaries(joined, date(2027, 3, 10), date(2027, 3, 11)) == 0
    assert anniversaries(date(2026, 12, 7), date(2026, 12, 7), date(2027, 12, 7)) == 1
    assert anniversaries(date(2024, 2, 29), date(2026, 12, 7), date(2027, 2, 28)) == 1


def test_only_days_above_45_are_paid():
    assert credited(40, 1) == 52
    assert excess_days(52) == 7
    assert excess_days(45) == 0
    assert amount_for(22000, 7) == 7000
