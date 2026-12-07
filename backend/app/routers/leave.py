"""Employee leave routes (``/api/leave``)."""

import asyncio
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request

from app.core.config import REQUEST_NOTIFY_EMAILS
from app.core.email import _request_email_html, _send_email
from app.core.log import logger
from app.core.security import get_current_user
from app.db import execute_query
from app.schemas.leave import LeaveRequest
from app.services import approval_flow
from app.services.leave_policy import BALANCE_TYPES, MAX_DAYS
from app.services.workdays import get_holiday_map, is_weekend


leave_router = APIRouter(prefix="/leave")


@leave_router.get("/balance")
async def get_leave_balance(request: Request):
    user = await get_current_user(request)
    return {"sick": user.get("sick_leave"), "marriage": user.get("marriage_leave") or 0, "earned": user.get("earned_leave") or 0, "loss_of_pay": user.get("loss_of_pay", 0), "wfh_limit": user.get("wfh_limit")}

@leave_router.post("/request")
async def create_leave_request(leave_data: LeaveRequest, request: Request):
    user = await get_current_user(request)

    start = datetime.strptime(leave_data.start_date, "%Y-%m-%d")
    end = datetime.strptime(leave_data.end_date, "%Y-%m-%d")

    # For half-day leave, start and end must be same date
    if leave_data.is_half_day:
        if leave_data.start_date != leave_data.end_date:
            raise HTTPException(status_code=400, detail="Half-day leave must be for a single date")
        if not leave_data.half_day_slot:
            raise HTTPException(status_code=400, detail="Choose the morning or afternoon half")
        working_days = 0.5
    else:
        working_days = 0
        holiday_dates = await get_holiday_map()
        current = start
        while current <= end:
            date_str = current.strftime("%Y-%m-%d")
            if not is_weekend(date_str) and date_str not in holiday_dates:
                working_days += 1
            current += timedelta(days=1)

    if working_days == 0:
        raise HTTPException(status_code=400, detail="Selected dates only contain weekends/holidays")

    limit = MAX_DAYS.get(leave_data.leave_type)
    if limit and working_days > limit:
        raise HTTPException(status_code=400, detail=f"{leave_data.leave_type.title()} leave is up to {limit} working days in one stretch")

    if leave_data.leave_type in BALANCE_TYPES:
        # Only the balance limits leave. Days already waiting for approval are spoken for.
        leave_field = f"{leave_data.leave_type}_leave"
        waiting = await execute_query(
            "SELECT COALESCE(SUM(days), 0) AS total FROM leave_requests WHERE user_id = %s AND leave_type = %s AND status = 'pending'",
            (user["id"], leave_data.leave_type), fetch_one=True
        )
        available = float(user.get(leave_field) or 0) - float(waiting["total"])
        if working_days > available:
            raise HTTPException(status_code=400, detail=f"Insufficient {leave_data.leave_type} leave balance. Available: {max(0, available):g} day(s)")

    leave_id = await execute_query(
        """INSERT INTO leave_requests (user_id, user_name, user_email, leave_type, start_date, end_date, days, reason, status, created_at, is_half_day, half_day_slot)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s, %s, %s)""",
        (user["id"], user["name"], user.get("email", ""), leave_data.leave_type, leave_data.start_date, leave_data.end_date, working_days, leave_data.reason, datetime.now(timezone.utc).isoformat(), 1 if leave_data.is_half_day else 0, leave_data.half_day_slot if leave_data.is_half_day else None),
        last_id=True
    )

    try:
        leave_label = leave_data.leave_type.replace("_", " ").title()
        dates = leave_data.start_date if leave_data.start_date == leave_data.end_date else f"{leave_data.start_date} to {leave_data.end_date}"
        html_body = _request_email_html("New Leave Request", user["name"], [
            ("Leave Type", f"{leave_label}{f' (Half Day, {leave_data.half_day_slot})' if leave_data.is_half_day else ''}"),
            ("Dates", f"{dates} ({working_days} day{'s' if working_days != 1 else ''})"),
            ("Reason", leave_data.reason or "-"),
        ])
        asyncio.get_event_loop().run_in_executor(None, _send_email, REQUEST_NOTIFY_EMAILS, f"Leave Request: {user['name']} ({leave_label})", html_body, "requests")
    except Exception as e:
        logger.warning(f"Leave request email dispatch failed: {e}")

    return {"id": str(leave_id), "user_id": str(user["id"]), "user_name": user["name"], "user_email": user.get("email", ""), "leave_type": leave_data.leave_type, "start_date": leave_data.start_date, "end_date": leave_data.end_date, "days": working_days, "reason": leave_data.reason, "status": "pending", "created_at": datetime.now(timezone.utc).isoformat(), "reviewed_by": None, "reviewed_at": None, "is_half_day": leave_data.is_half_day}

@leave_router.get("/my-requests")
async def get_my_leave_requests(request: Request):
    user = await get_current_user(request)
    rows = await execute_query(
        "SELECT * FROM leave_requests WHERE user_id = %s ORDER BY created_at DESC",
        (user["id"],), fetch_all=True
    )
    result = []
    for r in await approval_flow.with_stages("leave", rows):
        result.append({
            "awaiting": r["awaiting"], "manager_name": r["manager_name"], "manager_approved_by": r["manager_approved_by"],
            "id": str(r["id"]), "user_id": str(r["user_id"]), "user_name": r["user_name"], "user_email": r["user_email"],
            "leave_type": r["leave_type"], "start_date": r["start_date"], "end_date": r["end_date"],
            "days": r["days"], "reason": r["reason"], "status": r["status"],
            "created_at": r["created_at"], "reviewed_by": r["reviewed_by"], "reviewed_at": r["reviewed_at"],
            "is_half_day": bool(r.get("is_half_day", 0)), "half_day_slot": r.get("half_day_slot")
        })
    return result

@leave_router.delete("/{leave_id}")
async def cancel_leave_request(leave_id: str, request: Request):
    user = await get_current_user(request)
    leave_req = await execute_query("SELECT * FROM leave_requests WHERE id = %s", (int(leave_id),), fetch_one=True)
    if not leave_req:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if leave_req["user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized")
    if leave_req["status"] != "pending":
        raise HTTPException(status_code=400, detail="Can only cancel pending requests")
    await execute_query("DELETE FROM leave_requests WHERE id = %s", (int(leave_id),))
    return {"message": "Leave request cancelled"}
