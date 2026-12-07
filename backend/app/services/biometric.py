"""eSSL / ZKTeco biometric devices (e.g. MB160) that push punches to the portal ("Cloud Server" / ADMS).

The device calls ``/iclock/...`` on the portal's domain. A device only stores punches after an admin
approves its serial number, so a stranger who finds the URL cannot add attendance records.
Employees are matched by Employee Code: the device User ID is the code (``SC24001``) or just its digits (``24001``).
"""

import re
from datetime import datetime, timezone

from app.core.log import logger
from app.db import execute_query

VERIFY_NAMES = {"0": "Password", "1": "Fingerprint", "2": "Card", "3": "Password", "4": "Card", "15": "Face", "25": "Palm"}


async def ensure_tables():
    await execute_query("""
        CREATE TABLE IF NOT EXISTS biometric_devices (
            serial VARCHAR(64) PRIMARY KEY,
            approved TINYINT DEFAULT 0,
            last_seen VARCHAR(64),
            last_ip VARCHAR(64),
            first_seen VARCHAR(64)
        )
    """)
    await execute_query("""
        CREATE TABLE IF NOT EXISTS biometric_punches (
            id INT AUTO_INCREMENT PRIMARY KEY,
            serial VARCHAR(64) NOT NULL,
            pin VARCHAR(64) NOT NULL,
            punch_time VARCHAR(19) NOT NULL,
            punch_date VARCHAR(10) NOT NULL,
            status VARCHAR(8),
            verify VARCHAR(8),
            UNIQUE KEY uq_punch (serial, pin, punch_time),
            INDEX idx_punch_date (punch_date)
        )
    """)


async def touch_device(serial: str, ip: str) -> dict:
    """Record that a device called in; returns its row (new devices start unapproved)."""
    now = datetime.now(timezone.utc).isoformat()
    await execute_query(
        "INSERT INTO biometric_devices (serial, approved, first_seen, last_seen, last_ip) VALUES (%s, 0, %s, %s, %s) "
        "ON DUPLICATE KEY UPDATE last_seen = VALUES(last_seen), last_ip = VALUES(last_ip)",
        (serial, now, now, ip),
    )
    return await execute_query("SELECT * FROM biometric_devices WHERE serial = %s", (serial,), fetch_one=True)


def parse_attlog(body: str) -> list:
    """Lines of ``PIN<TAB>YYYY-MM-DD HH:MM:SS<TAB>status<TAB>verify...`` -> dicts; bad lines are skipped."""
    punches = []
    for line in body.splitlines():
        parts = line.strip().split("\t")
        if len(parts) < 2 or not parts[0].strip():
            parts = line.strip().split()          # some firmware separates with spaces
            if len(parts) >= 3 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[1]):
                parts = [parts[0], f"{parts[1]} {parts[2]}"] + parts[3:]
        if len(parts) < 2:
            continue
        when = parts[1].strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", when):
            continue
        punches.append({"pin": parts[0].strip()[:64], "time": when,
                        "status": (parts[2].strip() if len(parts) > 2 else "")[:8], "verify": (parts[3].strip() if len(parts) > 3 else "")[:8]})
    return punches


async def store_punches(serial: str, punches: list) -> int:
    saved = 0
    for p in punches:
        saved += await execute_query(
            "INSERT IGNORE INTO biometric_punches (serial, pin, punch_time, punch_date, status, verify) VALUES (%s, %s, %s, %s, %s, %s)",
            (serial, p["pin"], p["time"], p["time"][:10], p["status"], p["verify"]),
        ) or 0
    logger.info(f"Biometric device {serial}: {len(punches)} punches received, {saved} new")
    return saved


def _digits(code: str) -> str:
    return re.sub(r"\D", "", code or "")


def match_user(pin: str, users: list):
    """The user whose Employee Code equals the device User ID (case-insensitive), or whose code's digits do."""
    pin_l = pin.strip().lower()
    for u in users:
        if (u.get("employee_code") or "").strip().lower() == pin_l:
            return u
    if pin_l.isdigit():
        stripped = pin_l.lstrip("0")
        for u in users:
            digits = _digits(u.get("employee_code")).lstrip("0")
            if digits and digits == stripped:
                return u
    return None


# A repeat punch this soon after the first is the same Login pressed again, not a Logout
REPEAT_MINUTES = 5


def login_logout(times: list) -> tuple:
    """``(first, last)`` as HH:MM from one day's sorted ``YYYY-MM-DD HH:MM:SS`` punches. The first is the Login, the last the Logout."""
    first, last = (datetime.strptime(t, "%Y-%m-%d %H:%M:%S") for t in (times[0], times[-1]))
    return times[0][11:16], times[-1][11:16] if (last - first).total_seconds() >= REPEAT_MINUTES * 60 else None


async def day_summary(date: str, users: list) -> dict:
    """``{"rows": [...one per matched employee...], "unmatched": [pins with no employee]}`` for a date."""
    punches = await execute_query(
        "SELECT pin, punch_time, verify FROM biometric_punches WHERE punch_date = %s ORDER BY punch_time", (date,), fetch_all=True
    ) or []
    by_user, unmatched = {}, set()
    for p in punches:
        u = match_user(p["pin"], users)
        if not u:
            unmatched.add(p["pin"])
            continue
        by_user.setdefault(u["id"], []).append(p)
    rows = {}
    for uid, plist in by_user.items():
        first, last = login_logout([p["punch_time"] for p in plist])
        rows[uid] = {"pin": plist[0]["pin"], "first": first, "last": last,
                     "count": len(plist), "verify": VERIFY_NAMES.get(plist[0]["verify"] or "", None)}
    return {"by_user": rows, "unmatched": sorted(unmatched)}


async def user_days(user: dict, month: str) -> list:
    """One employee's punches per day for a month ``YYYY-MM``: ``[{date, first, last, count, verify, punches}]``, newest day first."""
    punches = await execute_query(
        "SELECT pin, punch_time, verify FROM biometric_punches WHERE punch_date LIKE %s ORDER BY punch_time", (month + "%",), fetch_all=True
    ) or []
    days = {}
    for p in punches:
        if match_user(p["pin"], [user]):
            days.setdefault(p["punch_time"][:10], []).append(p)
    result = []
    for d, pl in sorted(days.items(), reverse=True):
        first, last = login_logout([p["punch_time"] for p in pl])
        result.append({"date": d, "first": first, "last": last, "count": len(pl), "verify": VERIFY_NAMES.get(pl[0]["verify"] or ""),
                       "punches": [{"time": p["punch_time"][11:19], "verify": VERIFY_NAMES.get(p["verify"] or "")} for p in pl]})
    return result
