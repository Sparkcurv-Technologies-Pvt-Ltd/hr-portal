"""Birthday and work anniversary wishes, emailed to the employee at 9:00 AM office time on the day.

Each wish is sent once per person per day (``reminder_log`` has a unique key, so several backend processes can't double-send).
Someone with no birth date or joining date is skipped. Nothing is claimed while email is not set up, so it goes out once it is.
"""

import asyncio
from datetime import date, datetime, timezone

from app.core.config import APP_TIMEZONE, GMAIL_APP_PASSWORD, GMAIL_USER, WISHES_ENABLED, WISHES_TIME
from app.core.email import _send_email, _wish_email_html
from app.core.log import logger
from app.db import execute_query
from app.services.cm_reminders import _claim, _minutes

CHECK_INTERVAL_SECONDS = 300


def _on(day: date, month: int, dom: int) -> bool:
    """True if ``day`` is the given month and day; 29 February is marked on 28 February in other years."""
    if (month, dom) == (2, 29) and not _leap(day.year):
        return (day.month, day.day) == (2, 28)
    return (day.month, day.day) == (month, dom)


def _leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _parse(value: str):
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def is_birthday(dob: str, today: date) -> bool:
    d = _parse(dob)
    return bool(d) and d <= today and _on(today, d.month, d.day)


def anniversary_years(joined: str, today: date) -> int:
    """Completed years on this day when it is a work anniversary, else 0."""
    d = _parse(joined)
    if not d or d >= today or not _on(today, d.month, d.day):
        return 0
    return today.year - d.year


def _first_name(name: str) -> str:
    return (name or "").split()[0] if (name or "").strip() else "there"


async def send_wishes(now_local: datetime) -> int:
    if now_local.hour * 60 + now_local.minute < _minutes(WISHES_TIME, 9 * 60) or not GMAIL_USER or not GMAIL_APP_PASSWORD:
        return 0
    today = now_local.date()
    people = await execute_query("SELECT id, name, email, date_of_birth, date_of_joining, created_at FROM users WHERE email IS NOT NULL AND email != ''", fetch_all=True)
    sent = 0
    for p in (people or []):
        joined = p["date_of_joining"] or p["created_at"]
        wishes = []
        if is_birthday(p["date_of_birth"], today):
            wishes.append(("birthday", 0))
        if (years := anniversary_years(joined, today)):
            wishes.append(("anniversary", years))
        for kind, years in wishes:
            if not await _claim(p["id"], today.isoformat(), kind):
                continue
            subject = f"Happy Birthday, {_first_name(p['name'])}!" if kind == "birthday" else f"Happy Work Anniversary, {_first_name(p['name'])}!"
            html_body = _wish_email_html(kind, p["name"], years, _parse(joined))
            asyncio.get_event_loop().run_in_executor(None, _send_email, [p["email"]], subject, html_body, "wishes")
            sent += 1
    if sent:
        logger.info(f"Birthday and anniversary wishes sent: {sent}")
    return sent


async def _loop() -> None:
    while True:
        try:
            await send_wishes(datetime.now(timezone.utc).astimezone(APP_TIMEZONE))
        except Exception as e:
            logger.warning(f"Wishes scheduler error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)


def start_wishes() -> None:
    if WISHES_ENABLED:
        asyncio.create_task(_loop())
        logger.info(f"Birthday and anniversary wishes started (sent daily at {WISHES_TIME})")
