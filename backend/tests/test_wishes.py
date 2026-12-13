"""Birthday and work anniversary day checks (no database)."""
from datetime import date

from app.core.email import _wish_email_html
from app.services.wishes import anniversary_years, is_birthday


def test_birthday_matches_month_and_day():
    assert is_birthday("1995-12-14", date(2026, 12, 14))
    assert not is_birthday("1995-12-14", date(2026, 12, 15))
    assert not is_birthday("", date(2026, 12, 14))
    assert not is_birthday("2026-12-14", date(2026, 12, 13))


def test_leap_day_birthday_is_marked_on_28_february():
    assert is_birthday("2000-02-29", date(2027, 2, 28))
    assert not is_birthday("2000-02-29", date(2027, 3, 1))
    assert is_birthday("2000-02-29", date(2028, 2, 29))
    assert not is_birthday("2000-02-29", date(2028, 2, 28))


def test_anniversary_counts_completed_years():
    assert anniversary_years("2024-12-14", date(2026, 12, 14)) == 2
    assert anniversary_years("2025-12-14", date(2026, 12, 14)) == 1
    assert anniversary_years("2026-12-14", date(2026, 12, 14)) == 0     # the joining day itself
    assert anniversary_years("2024-12-15", date(2026, 12, 14)) == 0
    assert anniversary_years("", date(2026, 12, 14)) == 0


def test_emails_are_built():
    assert "Happy Birthday" in _wish_email_html("birthday", "Anu <b>")
    assert "&lt;b&gt;" in _wish_email_html("birthday", "Anu <b>")
    html = _wish_email_html("anniversary", "Wincy", 1, date(2025, 12, 14))
    assert "1 year" in html and "14 December 2025" in html and "Earned Leave" in html
