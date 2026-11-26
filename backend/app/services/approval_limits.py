"""Per-person limits on approving leave, WFH and permission requests.

Set by an admin in Role Access. An empty limit means no limit; admins are never limited.
A request over the limit stays pending for an admin. Rejecting is never limited.
"""

from datetime import datetime, timezone

from fastapi import HTTPException

from app.db import execute_query


FIELDS = ("leave_days", "wfh_days", "permission_hours")
NO_LIMITS = {f: None for f in FIELDS}


def _out(row: dict) -> dict:
    return {f: None if row.get(f) is None else float(row[f]) for f in FIELDS}


async def all_limits() -> dict:
    rows = await execute_query("SELECT * FROM approval_limits", fetch_all=True)
    return {r["user_id"]: _out(r) for r in (rows or [])}


async def get_limits(user_id: int) -> dict:
    row = await execute_query("SELECT * FROM approval_limits WHERE user_id = %s", (user_id,), fetch_one=True)
    return _out(row) if row else dict(NO_LIMITS)


async def set_limits(user_id: int, limits: dict, set_by: int) -> None:
    await execute_query("DELETE FROM approval_limits WHERE user_id = %s", (user_id,))
    if any(limits.get(f) is not None for f in FIELDS):
        await execute_query(
            "INSERT INTO approval_limits (user_id, leave_days, wfh_days, permission_hours, set_by, updated_at) VALUES (%s, %s, %s, %s, %s, %s)",
            (user_id, *(limits.get(f) for f in FIELDS), set_by, datetime.now(timezone.utc).isoformat())
        )


async def _month_total(table: str, expression: str, req: dict) -> float:
    """The employee's other requests that month already approved (finally, or by the reporting manager)."""
    row = await execute_query(
        f"SELECT COALESCE({expression}, 0) AS n FROM {table} WHERE user_id = %s AND id != %s AND SUBSTRING(date, 1, 7) = %s "
        "AND (status = 'approved' OR (status = 'pending' AND manager_approved_at IS NOT NULL))",
        (req["user_id"], req["id"], req["date"][:7]), fetch_one=True
    )
    return float(row["n"])


async def over_limit(kind: str, limits: dict, req: dict):
    """Why this request is more than ``limits`` allows, or None."""
    if kind == "leave":
        limit = limits["leave_days"]
        if limit is not None and float(req["days"]) > limit:
            return f"You can approve leave up to {limit:g} day(s); this one is {float(req['days']):g}."
    elif kind == "wfh":
        limit = limits["wfh_days"]
        if limit is not None:
            used = await _month_total("wfh_requests", "COUNT(*)", req)
            if used + 1 > limit:
                return f"You can approve up to {limit:g} WFH day(s) per person each month; {req['user_name']} already has {used:g}."
    else:
        limit = limits["permission_hours"]
        if limit is not None:
            used = await _month_total("permissions", "SUM(duration_minutes)", req) / 60
            if used + float(req["duration_minutes"]) / 60 > limit + 1e-9:
                return f"You can approve up to {limit:g} permission hour(s) per person each month; {req['user_name']} already has {used:.3g}."
    return None


async def check(kind: str, reviewer: dict, req: dict) -> None:
    """Refuse an approval over the reporting manager's limit."""
    reason = await over_limit(kind, await get_limits(reviewer["id"]), req)
    if reason:
        raise HTTPException(status_code=403, detail=f"{reason} Ask an admin to approve it.")
