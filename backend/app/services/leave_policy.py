"""The company's leave allowance.

Earned Leave (EL): 12 days credited on joining, then 12 on each work anniversary. It does not lapse; days above 45 on 31 December are paid in cash (el_encashment.py).
Sick Leave (SL): 12 days per calendar year; a joiner gets a share for the months left. Renewed every January.
Paternity and bereavement leave: up to 5 working days in one stretch. Maternity: as per law. None of these three has a balance.
Marriage leave has no fixed number: an admin sets it per employee. Casual Leave has ended; what was left moved into EL.
"""

import asyncio
from datetime import date, datetime

from app.core.config import ANNUAL_EARNED_LEAVE, ANNUAL_SICK_LEAVE, APP_TIMEZONE
from app.core.log import logger
from app.db import execute_query

# Leave types taken from a balance column named "<type>_leave"; the others have no balance
BALANCE_TYPES = ("sick", "earned", "marriage")
# Most working days in one request
MAX_DAYS = {"paternity": 5, "bereavement": 5}


def today() -> date:
    return datetime.now(APP_TIMEZONE).date()


def entitlement(joined: date, year: int) -> dict:
    """``{"earned": days, "sick": days}`` a new account starts with."""
    sick = ANNUAL_SICK_LEAVE
    if joined.year >= year:
        months = (12 - joined.month) + (1 if joined.day <= 15 else 0.5)
        sick = round(ANNUAL_SICK_LEAVE * months / 12 * 2) / 2      # to the nearest half day
    return {"earned": ANNUAL_EARNED_LEAVE, "sick": sick}


def anniversaries(joined: date, after: date, until: date) -> int:
    """Work anniversaries later than ``after`` and not later than ``until``."""
    count = 0
    for year in range(max(joined.year + 1, after.year), until.year + 1):
        try:
            day = joined.replace(year=year)
        except ValueError:      # joined on 29 February
            day = date(year, 2, 28)
        count += after < day <= until
    return count


def credited(balance: float, times: int) -> float:
    """The EL balance after ``times`` yearly credits. It may pass 45 during the year; the extra is paid at year end."""
    return float(balance or 0) + ANNUAL_EARNED_LEAVE * times


async def _start_earned_leave(day: date) -> None:
    """Once per account: unused Casual Leave moves into EL and this year's 12 days are credited."""
    await execute_query("UPDATE leave_requests r JOIN users u ON u.id = r.user_id SET r.leave_type = 'earned' "
                        "WHERE r.leave_type = 'casual' AND r.status = 'pending' AND u.el_credit_date IS NULL")
    # MySQL assigns left to right, so casual_leave is still there when EL is added up
    await execute_query("UPDATE users SET earned_leave = COALESCE(earned_leave, 0) + GREATEST(COALESCE(casual_leave, 0), 0) + %s, "
                        "casual_leave = 0, el_credit_date = %s WHERE el_credit_date IS NULL", (ANNUAL_EARNED_LEAVE, day.isoformat()))


async def credit_earned_leave(day: date) -> int:
    """Add 12 EL to everyone whose work anniversary has arrived. Returns how many were credited."""
    await _start_earned_leave(day)
    rows = await execute_query("SELECT id, earned_leave, date_of_joining, created_at, el_credit_date FROM users WHERE el_credit_date < %s", (day.isoformat(),), fetch_all=True)
    done = 0
    for u in (rows or []):
        try:
            joined = date.fromisoformat((u["date_of_joining"] or u["created_at"] or "")[:10])
        except ValueError:
            continue
        times = anniversaries(joined, date.fromisoformat(u["el_credit_date"]), day)
        if times:
            # The old date in the condition stops a second credit if two runs overlap
            done += await execute_query("UPDATE users SET earned_leave = %s, el_credit_date = %s WHERE id = %s AND el_credit_date = %s",
                                        (credited(u["earned_leave"], times), day.isoformat(), u["id"], u["el_credit_date"]))
    return done


async def renew_balances(year: int) -> int:
    """Give everyone not yet renewed for ``year`` the year's Sick Leave. Returns how many were renewed."""
    # Accounts that predate this rule keep their balances for the current year
    await execute_query("UPDATE users SET leave_year = %s WHERE leave_year IS NULL", (year,))
    return await execute_query("UPDATE users SET sick_leave = %s, leave_year = %s WHERE leave_year < %s", (ANNUAL_SICK_LEAVE, year, year))


async def _renewal_loop() -> None:
    while True:
        try:
            renewed = await renew_balances(today().year)
            if renewed:
                logger.info(f"Sick leave renewed for {renewed} employee(s)")
            from app.services import el_encashment      # imported here: it uses this module
            await el_encashment.record_year_end()      # before this year's credits
            credits = await credit_earned_leave(today())
            if credits:
                logger.info(f"Earned leave credited to {credits} employee(s)")
        except Exception as e:
            logger.warning(f"Leave balance renewal failed: {e}")
        await asyncio.sleep(3600)


def start_leave_renewal() -> None:
    asyncio.create_task(_renewal_loop())
