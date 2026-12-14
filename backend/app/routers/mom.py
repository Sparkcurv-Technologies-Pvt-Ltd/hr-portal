"""Morning standup minutes (``/api/mom``), held 9:30-9:45 AM.

A Reporting Manager (anyone with direct reports) writes one set of minutes per day for their team:
for each team member, their tasks and whether each is In progress, Completed or On hold.
The manager can edit it on the same day, then it locks. Admin and HR can always edit. Team members see
their own manager's minutes. Admin and HR see everything.
"""

import json
import re
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.core.config import APP_TIMEZONE
from app.core.security import get_current_user, is_superadmin
from app.db import execute_query


mom_router = APIRouter(prefix="/mom")

MAX_NOTES = 8000
MAX_TASKS = 60
STATUSES = ("in_progress", "completed", "on_hold")
STANDUP = "9:30 AM - 9:45 AM"


def _today() -> str:
    return datetime.now(APP_TIMEZONE).strftime("%Y-%m-%d")


def _is_admin(user: dict) -> bool:
    return is_superadmin(user) or user.get("stored_role") == "admin"


async def _team(manager_id: int) -> list:
    return await execute_query("SELECT id, name, department FROM users WHERE reporting_manager_id = %s ORDER BY name", (manager_id,), fetch_all=True) or []


class Task(BaseModel):
    user_id: int
    text: str
    status: str = "in_progress"


class MomBody(BaseModel):
    notes: str = ""
    attendee_ids: list[int] = []
    tasks: list[Task] = []


async def _clean(body: MomBody, manager_id: int) -> tuple:
    notes = body.notes.strip()
    if len(notes) > MAX_NOTES:
        raise HTTPException(status_code=400, detail=f"Notes are too long (up to {MAX_NOTES} characters)")
    team = {r["id"] for r in await _team(manager_id)}
    attendees = [i for i in dict.fromkeys(body.attendee_ids) if i in team]
    if len(body.tasks) > MAX_TASKS:
        raise HTTPException(status_code=400, detail=f"At most {MAX_TASKS} tasks")
    tasks = []
    for t in body.tasks:
        text = t.text.strip()
        if not text:
            continue
        if t.status not in STATUSES:
            raise HTTPException(status_code=400, detail="Status must be In progress, Completed or On hold")
        if t.user_id not in team:
            raise HTTPException(status_code=400, detail="Tasks can only be added for people in your team")
        tasks.append({"user_id": t.user_id, "text": text[:300], "status": t.status})
    if not tasks and not notes:
        raise HTTPException(status_code=400, detail="Add at least one task or a note")
    return notes, json.dumps(attendees), json.dumps(tasks)


async def _shape(r: dict, names: dict, user: dict) -> dict:
    attendees = json.loads(r["attendees"] or "[]")
    tasks = json.loads(r["tasks"] or "[]")
    day = str(r["meeting_date"])
    mine = int(user["id"]) == r["manager_id"]
    can_edit = _is_admin(user) or (mine and day == _today())
    team = [{"id": str(t["id"]), "name": t["name"]} for t in await _team(r["manager_id"])] if can_edit else []
    return {
        "id": str(r["id"]), "date": day, "time": STANDUP, "team": team, "manager_id": str(r["manager_id"]), "manager_name": names.get(r["manager_id"], ""),
        "notes": r["notes"] or "", "attendees": [{"id": str(i), "name": names.get(i, "")} for i in attendees],
        "tasks": [{**t, "user_id": str(t["user_id"]), "user_name": names.get(t["user_id"], "")} for t in tasks],
        "can_edit": can_edit,
        "can_tick": _is_admin(user) or mine,
    }


async def _names(rows: list) -> dict:
    ids = set()
    for r in rows:
        ids.add(r["manager_id"])
        ids.update(json.loads(r["attendees"] or "[]"))
        ids.update(t["user_id"] for t in json.loads(r["tasks"] or "[]"))
    if not ids:
        return {}
    got = await execute_query("SELECT id, name FROM users WHERE id IN (" + ",".join(["%s"] * len(ids)) + ")", tuple(ids), fetch_all=True)
    return {r["id"]: r["name"] for r in got or []}


@mom_router.get("/me")
async def my_role(request: Request):
    """What this person can do here: write minutes (has a team) and who is in the team."""
    user = await get_current_user(request)
    team = await _team(int(user["id"]))
    return {"is_manager": bool(team), "is_admin": _is_admin(user), "team": [{"id": str(t["id"]), "name": t["name"], "department": t["department"] or ""} for t in team], "today": _today()}


@mom_router.get("")
async def list_mom(request: Request, start: str = "", end: str = "", manager_id: int | None = None):
    user = await get_current_user(request)
    uid = int(user["id"])
    where, args = [], []
    if not _is_admin(user):
        # my own minutes, plus those written by the person I report to
        boss = await execute_query("SELECT reporting_manager_id FROM users WHERE id = %s", (uid,), fetch_one=True)
        allowed = [uid] + ([boss["reporting_manager_id"]] if boss and boss["reporting_manager_id"] else [])
        where.append("manager_id IN (" + ",".join(["%s"] * len(allowed)) + ")")
        args += allowed
    if manager_id:
        where.append("manager_id = %s")
        args.append(manager_id)
    for col, val, op in (("start", start, ">="), ("end", end, "<=")):
        if val:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
                raise HTTPException(status_code=400, detail=f"{col.capitalize()} date must be a valid date")
            where.append(f"meeting_date {op} %s")
            args.append(val)
    sql = "SELECT * FROM meeting_minutes" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY meeting_date DESC, id DESC LIMIT 100"
    rows = await execute_query(sql, tuple(args), fetch_all=True) or []
    names = await _names(rows)
    return [await _shape(r, names, user) for r in rows]


@mom_router.get("/missing")
async def missing_today(request: Request):
    """Admin/HR: managers who have not added today's minutes."""
    user = await get_current_user(request)
    if not _is_admin(user):
        raise HTTPException(status_code=403, detail="Only admins can see this")
    rows = await execute_query(
        """SELECT m.id, m.name, m.department FROM users m
           WHERE EXISTS (SELECT 1 FROM users t WHERE t.reporting_manager_id = m.id)
             AND NOT EXISTS (SELECT 1 FROM meeting_minutes x WHERE x.manager_id = m.id AND x.meeting_date = %s)
           ORDER BY m.name""", (_today(),), fetch_all=True)
    return [{"id": str(r["id"]), "name": r["name"], "department": r["department"] or ""} for r in rows or []]


@mom_router.post("")
async def add_mom(body: MomBody, request: Request):
    user = await get_current_user(request)
    uid = int(user["id"])
    if not await _team(uid):
        raise HTTPException(status_code=403, detail="Only a Reporting Manager (someone with team members) can add minutes")
    today = _today()
    if await execute_query("SELECT id FROM meeting_minutes WHERE manager_id = %s AND meeting_date = %s", (uid, today), fetch_one=True):
        raise HTTPException(status_code=400, detail="Today's minutes are already added. Edit them instead.")
    notes, attendees, tasks = await _clean(body, uid)
    now = datetime.now(APP_TIMEZONE).isoformat()
    mid = await execute_query("INSERT INTO meeting_minutes (manager_id, meeting_date, notes, attendees, tasks, created_at, updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                              (uid, today, notes, attendees, tasks, now, now), last_id=True)
    return {"id": str(mid), "message": "Minutes added"}


async def _load(mom_id: int) -> dict:
    r = await execute_query("SELECT * FROM meeting_minutes WHERE id = %s", (mom_id,), fetch_one=True)
    if not r:
        raise HTTPException(status_code=404, detail="Minutes not found")
    return r


@mom_router.put("/{mom_id}")
async def edit_mom(mom_id: int, body: MomBody, request: Request):
    user = await get_current_user(request)
    r = await _load(mom_id)
    mine = int(user["id"]) == r["manager_id"]
    if not (_is_admin(user) or mine):
        raise HTTPException(status_code=403, detail="You can't edit these minutes")
    if not _is_admin(user) and str(r["meeting_date"]) != _today():
        raise HTTPException(status_code=403, detail="Minutes can only be edited on the day they were added")
    notes, attendees, tasks = await _clean(body, r["manager_id"])
    await execute_query("UPDATE meeting_minutes SET notes=%s, attendees=%s, tasks=%s, updated_at=%s WHERE id=%s",
                        (notes, attendees, tasks, datetime.now(APP_TIMEZONE).isoformat(), mom_id))
    return {"message": "Minutes updated"}


class StatusBody(BaseModel):
    status: str


@mom_router.put("/{mom_id}/task/{index}")
async def set_task_status(mom_id: int, index: int, body: StatusBody, request: Request):
    """Change a task's status. Allowed any day, for the manager, admins, and the employee the task belongs to."""
    user = await get_current_user(request)
    r = await _load(mom_id)
    if body.status not in STATUSES:
        raise HTTPException(status_code=400, detail="Status must be In progress, Completed or On hold")
    tasks = json.loads(r["tasks"] or "[]")
    if not 0 <= index < len(tasks):
        raise HTTPException(status_code=404, detail="Task not found")
    if not (_is_admin(user) or int(user["id"]) == r["manager_id"] or int(user["id"]) == tasks[index]["user_id"]):
        raise HTTPException(status_code=403, detail="You can't change this task")
    tasks[index]["status"] = body.status
    await execute_query("UPDATE meeting_minutes SET tasks=%s WHERE id=%s", (json.dumps(tasks), mom_id))
    return {"message": "Saved"}
