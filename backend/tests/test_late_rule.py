"""Late-coming arithmetic (no database)."""

from app.services.late import late_minutes, pay_for_minutes, settlement


def utc(hhmm):  # India time -> stored UTC
    h, m = (int(x) for x in hhmm.split(":"))
    total = h * 60 + m - 330
    return f"2026-12-08T{total // 60:02d}:{total % 60:02d}:00+00:00"


def test_late_starts_after_shift_start():
    assert late_minutes(utc("09:15"), "") == 0
    assert late_minutes(utc("09:30"), "") == 0
    assert late_minutes(utc("10:05"), "") == 35
    assert late_minutes(utc("10:05"), "10:00-18:00") == 5


def test_permission_and_half_day():
    assert late_minutes(utc("10:30"), "", permission_minutes=60) == 0
    assert late_minutes(utc("11:00"), "", permission_minutes=60) == 30
    assert late_minutes(utc("13:30"), "", half_day="morning") == 0
    assert late_minutes(utc("13:45"), "", half_day="morning") == 15
    assert late_minutes(utc("09:45"), "", half_day="afternoon") == 15
    assert late_minutes(utc("13:30"), "", half_day="unknown") == 0


def test_only_full_two_hour_blocks_count():
    assert settlement(40, 0) == (0, 0)
    assert settlement(119, 5) == (0, 0)
    assert settlement(150, 5) == (0.5, 0)
    assert settlement(250, 5) == (1.0, 0)


def test_no_el_means_pay_for_the_time():
    assert settlement(150, 0) == (0, 120)
    assert settlement(250, 0.5) == (0.5, 120)
    assert round(pay_for_minutes(22000, 120), 2) == 250
