"""Biometric (eSSL / ZKTeco "ADMS" push protocol) endpoints.

``iclock_router`` is what the device calls (no login, answers in plain text, mounted without ``/api``).
``biometric_router`` is for the portal screens.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse

from app.core.config import APP_TIMEZONE
from app.core.permissions import effective_module_permissions, has_permission
from app.core.security import get_current_user, require_admin
from app.db import execute_query
from app.services import approval_flow, biometric

iclock_router = APIRouter(prefix="/iclock")
biometric_router = APIRouter(prefix="/biometric")


def _text(body: str) -> PlainTextResponse:
    return PlainTextResponse(body, media_type="text/plain")


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() or (request.client.host if request.client else ""))[:64]


@iclock_router.get("/cdata")
@iclock_router.get("/cdata.aspx")   # newer eSSL firmware (push 2.4.x) adds .aspx
async def device_handshake(request: Request, SN: str = ""):
    if not SN:
        return _text("OK")
    await biometric.touch_device(SN[:64], _client_ip(request))
    # Asks the device to send every stored punch (duplicates are ignored here) and to report as it happens
    return _text(f"GET OPTION FROM: {SN}\nATTLOGStamp=None\nOPERLOGStamp=9999\nATTPHOTOStamp=None\nErrorDelay=30\nDelay=10\n"
                 "TransTimes=00:00;14:00\nTransInterval=1\nTransFlag=TransData AttLog OpLog\nTimeZone=5.5\nRealtime=1\nEncrypt=None\n")


@iclock_router.post("/cdata")
@iclock_router.post("/cdata.aspx")   # newer eSSL firmware (push 2.4.x) adds .aspx
async def device_upload(request: Request, SN: str = "", table: str = ""):
    if not SN:
        return _text("OK")
    device = await biometric.touch_device(SN[:64], _client_ip(request))
    if table.upper() == "ATTLOG" and device and device["approved"]:
        body = (await request.body()).decode("utf-8", errors="ignore")
        punches = biometric.parse_attlog(body)
        await biometric.store_punches(SN[:64], punches)
        return _text(f"OK: {len(punches)}")
    return _text("OK")          # other tables (operation log, photos) and unapproved devices are acknowledged and dropped


@iclock_router.get("/getrequest")
@iclock_router.get("/getrequest.aspx")   # newer eSSL firmware (push 2.4.x) adds .aspx
async def device_poll(request: Request, SN: str = ""):
    if SN:
        await biometric.touch_device(SN[:64], _client_ip(request))
    return _text("OK")


@iclock_router.post("/devicecmd")
@iclock_router.post("/devicecmd.aspx")   # newer eSSL firmware (push 2.4.x) adds .aspx
async def device_command_result():
    return _text("OK")


# ── Portal screens ───────────────────────────────────────────────────────────

async def _viewer_scope(request: Request):
    """``(viewer, scoped to own team?)``: admins and people ticked for Attendance see everyone, reporting managers their team."""
    user = await get_current_user(request)
    if user["role"] == "admin" or has_permission(await effective_module_permissions(user), "attendance", "view"):
        return user, False
    if await approval_flow.has_reports(user["id"]):
        return user, True
    raise HTTPException(status_code=403, detail="You don't have access to attendance")


@biometric_router.get("/day")
async def biometric_day(request: Request, date: str = ""):
    viewer, team_only = await _viewer_scope(request)
    if not date:
        date = datetime.now(APP_TIMEZONE).strftime("%Y-%m-%d")
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Date must look like 2026-12-03")
    team_sql, args = (" AND reporting_manager_id = %s AND id != %s", (viewer["id"], viewer["id"])) if team_only else ("", None)
    users = await execute_query(
        f"SELECT id, name, employee_code, department FROM users WHERE role IN ('employee', 'manager'){team_sql} ORDER BY name", args, fetch_all=True
    ) or []
    all_users = users if not team_only else await execute_query("SELECT id, name, employee_code, department FROM users", fetch_all=True) or []
    summary = await biometric.day_summary(date, all_users)
    attendance = {a["user_id"]: a for a in (await execute_query("SELECT user_id, clock_in FROM attendance WHERE date = %s", (date,), fetch_all=True) or [])}

    rows = []
    for u in users:
        punch = summary["by_user"].get(u["id"])
        att = attendance.get(u["id"])
        portal_in = None
        if att and att.get("clock_in"):
            try:
                portal_in = datetime.fromisoformat(att["clock_in"]).astimezone(APP_TIMEZONE).strftime("%H:%M")
            except ValueError:
                portal_in = None
        if not punch and not portal_in:
            continue
        rows.append({"employee_id": str(u["id"]), "name": u["name"], "employee_code": u["employee_code"], "department": u["department"],
                     "device_in": punch["first"] if punch else None, "device_out": punch["last"] if punch else None,
                     "punches": punch["count"] if punch else 0, "verified_by": punch["verify"] if punch else None, "portal_in": portal_in})
    result = {"date": date, "rows": rows, "unmatched_ids": [] if team_only else summary["unmatched"]}
    if not team_only:
        result["devices"] = await execute_query("SELECT serial, approved, last_seen, last_ip FROM biometric_devices ORDER BY first_seen", fetch_all=True) or []
    return result


@biometric_router.get("/employee/{employee_id}")
async def biometric_employee(employee_id: int, request: Request, month: str = ""):
    """Every punch of one employee for a month, by date. Your own, or anyone you can see in attendance."""
    user = await get_current_user(request)
    employee = await execute_query("SELECT id, name, employee_code, reporting_manager_id FROM users WHERE id = %s", (employee_id,), fetch_one=True)
    if employee_id != user["id"]:
        _, team_only = await _viewer_scope(request)
        if team_only and (not employee or employee["reporting_manager_id"] != user["id"]):
            raise HTTPException(status_code=403, detail="You can only see your own team")
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    month = month or datetime.now(APP_TIMEZONE).strftime("%Y-%m")
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        raise HTTPException(status_code=400, detail="Month must look like 2026-12")
    return {"name": employee["name"], "employee_code": employee["employee_code"], "month": month, "days": await biometric.user_days(employee, month)}


@biometric_router.post("/devices/{serial}/approval")
async def set_device_approval(serial: str, request: Request, approved: bool = True):
    await require_admin(request)
    changed = await execute_query("UPDATE biometric_devices SET approved = %s WHERE serial = %s", (1 if approved else 0, serial))
    if not changed and not await execute_query("SELECT serial FROM biometric_devices WHERE serial = %s", (serial,), fetch_one=True):
        raise HTTPException(status_code=404, detail="Device not found")
    return {"serial": serial, "approved": approved}
