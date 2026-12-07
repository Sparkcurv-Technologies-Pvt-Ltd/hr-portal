"""Earned Leave above 45 days on 31 December is paid in cash at the daily wage rate.

When a year has ended, each balance is looked at once: the days above 45 are taken off and recorded.
They are paid on the next payslip made for that person (normally December's, made in January).
"""

from datetime import datetime, timezone

from app.core.config import EL_ENCASH_FROM_YEAR, MAX_EARNED_LEAVE, SUPERADMIN_EMAILS, WORKING_DAYS_PER_MONTH
from app.db import execute_query
from app.services import late
from app.services.leave_policy import today


def excess_days(balance: float) -> float:
    return max(0.0, float(balance or 0) - MAX_EARNED_LEAVE)


def amount_for(basic_salary: float, days: float) -> float:
    """Same daily rate as a Loss of Pay day."""
    return round((basic_salary or 0) / WORKING_DAYS_PER_MONTH * days, 2)


async def record_year_end() -> None:
    """Look at last year's closing balances, once per person."""
    year = today().year - 1
    if year < EL_ENCASH_FROM_YEAR:
        return
    rows = await execute_query("SELECT id, email FROM users WHERE id NOT IN (SELECT user_id FROM el_encashments WHERE year = %s)", (year,), fetch_all=True)
    for u in (rows or []):
        if (u["email"] or "").lower() in SUPERADMIN_EMAILS:
            continue
        await late.settle(u["id"], 12, year)      # December's late coming is taken from EL first
        user = await execute_query("SELECT earned_leave FROM users WHERE id = %s", (u["id"],), fetch_one=True)
        days = excess_days(user["earned_leave"])
        # A row is saved even for 0 days, so later credits are never counted for this year
        created = await execute_query("INSERT IGNORE INTO el_encashments (user_id, year, days, created_at) VALUES (%s, %s, %s, %s)",
                                      (u["id"], year, days, datetime.now(timezone.utc).isoformat()))
        if created and days:
            await execute_query("UPDATE users SET earned_leave = earned_leave - %s WHERE id = %s", (days, u["id"]))


async def unpaid_days(user_id: int) -> float:
    row = await execute_query("SELECT COALESCE(SUM(days), 0) AS days FROM el_encashments WHERE user_id = %s AND payslip_id IS NULL", (user_id,), fetch_one=True)
    return float(row["days"] or 0)


async def mark_paid(user_id: int, payslip_id: int) -> None:
    await execute_query("UPDATE el_encashments SET payslip_id = %s WHERE user_id = %s AND payslip_id IS NULL AND days > 0", (payslip_id, user_id))


async def release(payslip_id: int) -> None:
    """A deleted payslip's days wait for the next one."""
    await execute_query("UPDATE el_encashments SET payslip_id = NULL WHERE payslip_id = %s", (payslip_id,))
