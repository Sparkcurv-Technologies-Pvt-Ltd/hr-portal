"""Shift roster (``/api/roster``): who works which shift on which day.

Planning only: it does not change attendance, late-coming or salary rules.
Superadmins and the Admin(HR) role plan the roster; everybody else sees only their own shifts.
"""

import re
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.core.security import get_current_user, is_superadmin
from app.db import execute_query


roster_router = APIRouter(prefix="/roster")

MAX_RANGE_DAYS = 62
DEFAULT_SHIFTS = [  # name, start, end, colour, day off
    ("General", "09:30", "17:30", "#2563EB", 0),
    ("Morning", "06:00", "14:00", "#F59E0B", 0),
    ("Afternoon", "14:00", "22:00", "#8B5CF6", 0),
    ("Night", "22:00", "06:00", "#0F172A", 0),
    ("Week Off", "", "", "#94A3B8", 1),
]


def can_plan(user: dict) -> bool:
    return is_superadmin(user) or user.get("stored_role") == "admin"


async def require_planner(request: Request) -> dict:
    user = await get_current_user(request)
    if not can_plan(user):
        raise HTTPException(status_code=403, detail="Only admins can plan the shift roster")
    return user


async def seed_default_shifts() -> None:
    """Add the five starter shifts once, when there are none yet."""
    if await execute_query("SELECT id FROM shifts LIMIT 1", fetch_one=True):
        return
    for i, (name, start, end, colour, off) in enumerate(DEFAULT_SHIFTS):
        await execute_query("INSERT INTO shifts (name, start_time, end_time, color, is_off, sort_order) VALUES (%s,%s,%s,%s,%s,%s)", (name, start, end, colour, off, i))


def _day(value: str, label: str = "Date") -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{label} must be a valid date")


def _days(start: str, end: str):
    a, b = _day(start, "Start date"), _day(end, "End date")
    if b < a:
        raise HTTPException(status_code=400, detail="End date can't be before the start date")
    if (b - a).days + 1 > MAX_RANGE_DAYS:
        raise HTTPException(status_code=400, detail=f"Pick at most {MAX_RANGE_DAYS} days at a time")
    return [(a + timedelta(days=i)).strftime("%Y-%m-%d") for i in range((b - a).days + 1)]


def _time(value: str, label: str) -> str:
    value = (value or "").strip()
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
        raise HTTPException(status_code=400, detail=f"{label} must be a time like 09:30")
    return value


async def _shift_ok(shift_id) -> None:
    if shift_id is not None and not await execute_query("SELECT id FROM shifts WHERE id = %s", (int(shift_id),), fetch_one=True):
        raise HTTPException(status_code=404, detail="Shift not found")


def _shift_row(r: dict) -> dict:
    return {"id": str(r["id"]), "name": r["name"], "start_time": r["start_time"] or "", "end_time": r["end_time"] or "", "color": r["color"] or "#2563EB", "is_off": bool(r["is_off"])}


class ShiftBody(BaseModel):
    name: str
    start_time: str = ""
    end_time: str = ""
    color: str = "#2563EB"
    is_off: bool = False


def _clean_shift(body: ShiftBody) -> tuple:
    name = body.name.strip()
    if not name or len(name) > 40:
        raise HTTPException(status_code=400, detail="Shift name is required (up to 40 characters)")
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", body.color or ""):
        raise HTTPException(status_code=400, detail="Pick a valid colour")
    if body.is_off:
        return name, "", "", body.color, 1
    return name, _time(body.start_time, "Start time"), _time(body.end_time, "End time"), body.color, 0


@roster_router.get("/shifts")
async def list_shifts(request: Request):
    await get_current_user(request)
    rows = await execute_query("SELECT * FROM shifts ORDER BY sort_order, id", fetch_all=True)
    return [_shift_row(r) for r in rows or []]


@roster_router.post("/shifts")
async def add_shift(body: ShiftBody, request: Request):
    await require_planner(request)
    name, start, end, colour, off = _clean_shift(body)
    if await execute_query("SELECT id FROM shifts WHERE name = %s", (name,), fetch_one=True):
        raise HTTPException(status_code=400, detail="A shift with this name already exists")
    nxt = await execute_query("SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM shifts", fetch_one=True)
    sid = await execute_query("INSERT INTO shifts (name, start_time, end_time, color, is_off, sort_order) VALUES (%s,%s,%s,%s,%s,%s)", (name, start, end, colour, off, nxt["n"]), last_id=True)
    return _shift_row(await execute_query("SELECT * FROM shifts WHERE id = %s", (sid,), fetch_one=True))


@roster_router.put("/shifts/{shift_id}")
async def edit_shift(shift_id: int, body: ShiftBody, request: Request):
    await require_planner(request)
    await _shift_ok(shift_id)
    name, start, end, colour, off = _clean_shift(body)
    if await execute_query("SELECT id FROM shifts WHERE name = %s AND id <> %s", (name, shift_id), fetch_one=True):
        raise HTTPException(status_code=400, detail="A shift with this name already exists")
    await execute_query("UPDATE shifts SET name=%s, start_time=%s, end_time=%s, color=%s, is_off=%s WHERE id=%s", (name, start, end, colour, off, shift_id))
    return _shift_row(await execute_query("SELECT * FROM shifts WHERE id = %s", (shift_id,), fetch_one=True))


@roster_router.delete("/shifts/{shift_id}")
async def delete_shift(shift_id: int, request: Request):
    await require_planner(request)
    await _shift_ok(shift_id)
    used = await execute_query("SELECT COUNT(*) AS n FROM shift_roster WHERE shift_id = %s", (shift_id,), fetch_one=True)
    if used and used["n"]:
        raise HTTPException(status_code=400, detail=f"This shift is used on {used['n']} roster day(s). Change those days first.")
    await execute_query("DELETE FROM shifts WHERE id = %s", (shift_id,))
    return {"message": "Shift deleted"}


@roster_router.get("")
async def get_roster(start: str, end: str, request: Request):
    """Planners get everyone; other people get only their own days."""
    user = await get_current_user(request)
    days = _days(start, end)
    planner = can_plan(user)
    if planner:
        users = await execute_query("SELECT id, name, department, employee_code FROM users ORDER BY name", fetch_all=True)
        rows = await execute_query("SELECT user_id, roster_date, shift_id FROM shift_roster WHERE roster_date BETWEEN %s AND %s", (days[0], days[-1]), fetch_all=True)
    else:
        users = await execute_query("SELECT id, name, department, employee_code FROM users WHERE id = %s", (int(user["id"]),), fetch_all=True)
        rows = await execute_query("SELECT user_id, roster_date, shift_id FROM shift_roster WHERE user_id = %s AND roster_date BETWEEN %s AND %s", (int(user["id"]), days[0], days[-1]), fetch_all=True)
    shifts = await execute_query("SELECT * FROM shifts ORDER BY sort_order, id", fetch_all=True)
    return {
        "can_edit": planner,
        "shifts": [_shift_row(r) for r in shifts or []],
        "users": [{"id": str(u["id"]), "name": u["name"], "department": u["department"] or "", "employee_code": u["employee_code"] or ""} for u in users or []],
        "entries": [{"user_id": str(r["user_id"]), "date": str(r["roster_date"]), "shift_id": str(r["shift_id"])} for r in rows or []],
    }


class EntryBody(BaseModel):
    user_id: int
    date: str
    shift_id: int | None = None   # None clears the day


@roster_router.put("/entry")
async def set_entry(body: EntryBody, request: Request):
    await require_planner(request)
    _day(body.date)
    await _shift_ok(body.shift_id)
    if not await execute_query("SELECT id FROM users WHERE id = %s", (body.user_id,), fetch_one=True):
        raise HTTPException(status_code=404, detail="Employee not found")
    await _write(body.user_id, body.date, body.shift_id)
    return {"message": "Saved"}


async def _write(user_id: int, day: str, shift_id) -> None:
    if shift_id is None:
        await execute_query("DELETE FROM shift_roster WHERE user_id = %s AND roster_date = %s", (user_id, day))
    else:
        await execute_query("INSERT INTO shift_roster (user_id, roster_date, shift_id) VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE shift_id = VALUES(shift_id)", (user_id, day, shift_id))


class FillBody(BaseModel):
    user_ids: list[int]
    start: str
    end: str
    shift_id: int | None = None
    skip_sundays: bool = False


@roster_router.post("/fill")
async def fill_range(body: FillBody, request: Request):
    """Give the same shift (or clear it) to chosen people for a range of days."""
    await require_planner(request)
    days = _days(body.start, body.end)
    await _shift_ok(body.shift_id)
    if not body.user_ids:
        raise HTTPException(status_code=400, detail="Pick at least one employee")
    known = {r["id"] for r in await execute_query("SELECT id FROM users WHERE id IN (" + ",".join(["%s"] * len(body.user_ids)) + ")", tuple(body.user_ids), fetch_all=True) or []}
    count = 0
    for uid in body.user_ids:
        if uid not in known:
            continue
        for d in days:
            if body.skip_sundays and _day(d).weekday() == 6:
                continue
            await _write(uid, d, body.shift_id)
            count += 1
    return {"message": f"Updated {count} day(s)", "days": count}


class CopyBody(BaseModel):
    week_start: str      # the 7 days from here are copied
    repeat: int = 1      # onto this many following weeks


@roster_router.post("/copy")
async def copy_week(body: CopyBody, request: Request):
    """Repeat one week's plan (for everyone) onto the next ``repeat`` weeks."""
    await require_planner(request)
    first = _day(body.week_start, "Week start")
    if not 1 <= body.repeat <= 8:
        raise HTTPException(status_code=400, detail="Repeat between 1 and 8 weeks")
    src = [(first + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]
    rows = await execute_query("SELECT user_id, roster_date, shift_id FROM shift_roster WHERE roster_date BETWEEN %s AND %s", (src[0], src[-1]), fetch_all=True)
    if not rows:
        raise HTTPException(status_code=400, detail="That week has no shifts to copy")
    count = 0
    for w in range(1, body.repeat + 1):
        for r in rows:
            target = (_day(str(r["roster_date"])) + timedelta(days=7 * w)).strftime("%Y-%m-%d")
            await _write(r["user_id"], target, r["shift_id"])
            count += 1
    return {"message": f"Copied {count} day(s) onto the next {body.repeat} week(s)", "days": count}
