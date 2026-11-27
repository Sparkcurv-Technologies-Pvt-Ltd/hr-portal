"""The company's fixed leave allowance.

Casual and sick leave are 12 days each per calendar year. Someone joining during the year gets
one day for each month after the joining month, plus one for the joining month if they joined on
or before the 15th, or half a day if later. Balances are renewed every January; unused days lapse.
Marriage leave has no fixed number: an admin sets it per employee.
"""

import asyncio
from datetime import date, datetime

from app.core.config import ANNUAL_CASUAL_LEAVE, ANNUAL_SICK_LEAVE, APP_TIMEZONE
from app.core.log import logger
from app.db import execute_query


def today() -> date:
    return datetime.now(APP_TIMEZONE).date()


def _share(annual: float, joined: date) -> float:
    months = (12 - joined.month) + (1 if joined.day <= 15 else 0.5)
    return round(annual * months / 12 * 2) / 2      # to the nearest half day


def entitlement(joined: date, year: int) -> dict:
    """``{"casual": days, "sick": days}`` for ``year``, given the joining date."""
    if joined.year < year:
        return {"casual": ANNUAL_CASUAL_LEAVE, "sick": ANNUAL_SICK_LEAVE}
    return {"casual": _share(ANNUAL_CASUAL_LEAVE, joined), "sick": _share(ANNUAL_SICK_LEAVE, joined)}


async def renew_balances(year: int) -> int:
    """Give everyone not yet renewed for ``year`` the full allowance. Returns how many were renewed."""
    # Accounts that predate this rule keep their balances for the current year
    await execute_query("UPDATE users SET leave_year = %s WHERE leave_year IS NULL", (year,))
    return await execute_query(
        "UPDATE users SET casual_leave = %s, sick_leave = %s, leave_year = %s WHERE leave_year < %s AND role != 'admin'",
        (ANNUAL_CASUAL_LEAVE, ANNUAL_SICK_LEAVE, year, year)
    )


async def _renewal_loop() -> None:
    while True:
        try:
            renewed = await renew_balances(today().year)
            if renewed:
                logger.info(f"Leave balances renewed for {renewed} employee(s)")
        except Exception as e:
            logger.warning(f"Leave balance renewal failed: {e}")
        await asyncio.sleep(3600)


def start_leave_renewal() -> None:
    asyncio.create_task(_renewal_loop())
