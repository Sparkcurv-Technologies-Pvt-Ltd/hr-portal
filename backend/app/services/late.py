"""Late coming. Minutes after the shift start (9:30 by default) are added up for each calendar month.

Every complete 2 hours takes half a day of Earned Leave (EL). A block that EL cannot cover is deducted from pay for the
time lost. Less than 2 hours is ignored and nothing carries forward. A month is settled once, after it has ended.
Late minutes are not also counted against the 8-hour day (no second penalty as a short day).
"""

from datetime import datetime, timezone

from app.core.config import APP_TIMEZONE, LATE_RULE_FROM, REQUIRED_WORK_HOURS, SUPERADMIN_EMAILS, WORKING_DAYS_PER_MONTH
from app.db import execute_query
from app.services.workdays import parse_shift

BLOCK_MINUTES = 120
EL_PER_BLOCK = 0.5


def late_minutes(clock_in: str, shift: str, permission_minutes: int = 0, half_day: str = None) -> int:
    """Whole minutes between the expected start and the Login, less approved permission that day.

    ``half_day`` is the approved half-day leave: "morning" moves the start 4 hours later, "afternoon" leaves it,
    and an older request without a half ("unknown") is never counted as late."""
    if half_day == "unknown" or not clock_in:
        return 0
    moment = datetime.fromisoformat(clock_in)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    local = moment.astimezone(APP_TIMEZONE)
    hour, minute = (int(x) for x in parse_shift(shift)["start"].split(":")[:2])
    start = hour * 60 + minute + (REQUIRED_WORK_HOURS * 30 if half_day == "morning" else 0)
    late = (local.hour * 60 + local.minute) - start
    return max(0, late - int(permission_minutes or 0))


def settlement(total_minutes: int, el_balance: float) -> tuple:
    """``(el_days, unpaid_minutes)`` for one month's late time."""
    blocks = total_minutes // BLOCK_MINUTES
    covered = min(blocks, int(max(0, el_balance or 0) / EL_PER_BLOCK))
    return covered * EL_PER_BLOCK, (blocks - covered) * BLOCK_MINUTES


def pay_for_minutes(basic_salary: float, minutes: int) -> float:
    return basic_salary / WORKING_DAYS_PER_MONTH / (REQUIRED_WORK_HOURS * 60) * minutes


def _bounds(month: int, year: int) -> tuple:
    end = f"{year + 1}-01-01" if month == 12 else f"{year}-{month + 1:02d}-01"
    return max(f"{year}-{month:02d}-01", LATE_RULE_FROM), end


async def month_late(user_id: int, month: int, year: int) -> dict:
    """``{"total": minutes, "days": [{"date", "minutes"}]}`` for one person and month."""
    start, end = _bounds(month, year)
    user = await execute_query("SELECT shift FROM users WHERE id = %s", (user_id,), fetch_one=True)
    rows = await execute_query("SELECT date, MIN(clock_in) AS clock_in FROM attendance WHERE user_id = %s AND date >= %s AND date < %s GROUP BY date ORDER BY date",
                               (user_id, start, end), fetch_all=True)
    permissions = await execute_query("SELECT date, SUM(duration_minutes) AS minutes FROM permissions WHERE user_id = %s AND status = 'approved' AND date >= %s AND date < %s GROUP BY date",
                                      (user_id, start, end), fetch_all=True)
    half = await execute_query("SELECT start_date, half_day_slot FROM leave_requests WHERE user_id = %s AND is_half_day = 1 AND status = 'approved' AND start_date >= %s AND start_date < %s",
                               (user_id, start, end), fetch_all=True)
    allowed = {r["date"]: int(r["minutes"] or 0) for r in (permissions or [])}
    half_days = {r["start_date"]: r["half_day_slot"] or "unknown" for r in (half or [])}
    days = []
    for r in (rows or []):
        minutes = late_minutes(r["clock_in"], user["shift"] if user else "", allowed.get(r["date"], 0), half_days.get(r["date"]))
        if minutes:
            days.append({"date": r["date"], "minutes": minutes})
    return {"total": sum(d["minutes"] for d in days), "days": days}


def month_over(month: int, year: int) -> bool:
    now = datetime.now(APP_TIMEZONE)
    return (year, month) < (now.year, now.month)


async def settle(user_id: int, month: int, year: int) -> dict:
    """The saved result for a finished month, taking the EL the first time. None while the month is still running or before the rule started."""
    if not month_over(month, year) or _bounds(month, year)[0] >= _bounds(month, year)[1]:
        return None
    query = "SELECT late_minutes, el_days, unpaid_minutes FROM late_settlements WHERE user_id = %s AND month = %s AND year = %s"
    saved = await execute_query(query, (user_id, month, year), fetch_one=True)
    if saved:
        return saved
    total = (await month_late(user_id, month, year))["total"]
    user = await execute_query("SELECT earned_leave, email FROM users WHERE id = %s", (user_id,), fetch_one=True)
    if not user or (user["email"] or "").lower() in SUPERADMIN_EMAILS:
        return None
    el_days, unpaid = settlement(total, user["earned_leave"])
    # The unique key lets only one caller create the row, so EL is taken only once
    created = await execute_query("INSERT IGNORE INTO late_settlements (user_id, month, year, late_minutes, el_days, unpaid_minutes, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                                  (user_id, month, year, total, el_days, unpaid, datetime.now(timezone.utc).isoformat()))
    if created and el_days:
        await execute_query("UPDATE users SET earned_leave = earned_leave - %s WHERE id = %s", (el_days, user_id))
    return await execute_query(query, (user_id, month, year), fetch_one=True)


async def settle_last_month() -> None:
    now = datetime.now(APP_TIMEZONE)
    month, year = (12, now.year - 1) if now.month == 1 else (now.month - 1, now.year)
    for u in (await execute_query("SELECT id FROM users", fetch_all=True) or []):
        await settle(u["id"], month, year)
