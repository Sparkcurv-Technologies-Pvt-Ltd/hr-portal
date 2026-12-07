"""Biometric punch parsing and employee matching (no database needed)."""
from app.services import biometric

USERS = [{"id": 1, "employee_code": "SC24001"}, {"id": 2, "employee_code": "SC24017"}, {"id": 3, "employee_code": ""}]


def test_parse_tab_separated_attlog():
    body = "24001\t2026-12-03 09:02:11\t0\t1\t0\t0\n24017\t2026-12-03 18:05:00\t1\t15\t0\t0\nbad line\n"
    punches = biometric.parse_attlog(body)
    assert [(p["pin"], p["time"], p["verify"]) for p in punches] == [("24001", "2026-12-03 09:02:11", "1"), ("24017", "2026-12-03 18:05:00", "15")]


def test_parse_space_separated_attlog():
    assert biometric.parse_attlog("24001 2026-12-03 09:02:11 0 1")[0]["time"] == "2026-12-03 09:02:11"


def test_match_by_code_or_digits():
    assert biometric.match_user("SC24001", USERS)["id"] == 1
    assert biometric.match_user("sc24001", USERS)["id"] == 1
    assert biometric.match_user("24017", USERS)["id"] == 2
    assert biometric.match_user("024017", USERS)["id"] == 2
    assert biometric.match_user("999", USERS) is None
    assert biometric.match_user("0", USERS) is None


def test_first_punch_is_login_and_last_is_logout():
    day = "2026-12-07 "
    assert biometric.login_logout([day + t for t in ("09:30:00", "13:00:00", "13:30:00", "17:30:10")]) == ("09:30", "17:30")
    assert biometric.login_logout([day + "09:30:00", day + "09:31:20"]) == ("09:30", None)
    assert biometric.login_logout([day + "09:30:00"]) == ("09:30", None)
