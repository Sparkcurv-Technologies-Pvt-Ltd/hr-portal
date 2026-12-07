"""Approval in two steps for leave, WFH and permission requests.

The employee's reporting manager (a person of any role) approves, then an admin gives final approval.
A request goes straight to an admin when there is no reporting manager, the reporting manager is an
admin, or it is over that manager's approval limit. Until the final decision the status stays
``pending``, so balances, payroll and cancelling work as before.
"""

from datetime import datetime, timezone

from fastapi import HTTPException

from app.core.permissions import effective_module_permissions, has_permission
from app.core.security import is_superadmin
from app.db import execute_query
from app.services import approval_limits


# kind: (table, label used in messages)
KINDS = {"leave": ("leave_requests", "Leave request"), "wfh": ("wfh_requests", "WFH request"), "permission": ("permissions", "Permission request")}


async def scope(viewer: dict) -> tuple:
    """``(sees_all, gives_final)``: superadmins both; others only what a superadmin ticked for "approvals" in Role Access
    (View = see everyone's requests, Create/Edit = give the final approval or reject)."""
    if is_superadmin(viewer):
        return True, True
    perms = await effective_module_permissions(viewer)
    final = has_permission(perms, "approvals", "edit")
    return final or has_permission(perms, "approvals", "view"), final


# The final step of these leave types is open to everyone with the Admin role, without a Role Access tick
ADMIN_LEAVE_TYPES = ("maternity", "paternity", "bereavement")


def admin_role_leave(kind: str, viewer: dict, req: dict) -> bool:
    """True if ``viewer`` may give the final decision on ``req`` through the Admin role. Never on their own request."""
    return (kind == "leave" and viewer.get("stored_role") == "admin" and bool(req)
            and req.get("leave_type") in ADMIN_LEAVE_TYPES and int(req["user_id"]) != int(viewer["id"]))


async def has_reports(user_id: int) -> bool:
    return bool(await execute_query("SELECT id FROM users WHERE reporting_manager_id = %s AND id != %s LIMIT 1", (user_id, user_id), fetch_one=True))


async def _approvers() -> tuple:
    """``({employee_id: reporting manager}, {user_id: limits})``."""
    rows = await execute_query(
        "SELECT u.id, m.id AS manager_id, m.name AS manager_name FROM users u JOIN users m ON m.id = u.reporting_manager_id "
        "WHERE m.role != 'admin' AND m.id != u.id", fetch_all=True
    )
    return {r["id"]: r for r in (rows or [])}, await approval_limits.all_limits()


async def _stage(kind: str, req: dict, managers: dict, limits: dict) -> dict:
    """``awaiting`` is "manager", "admin" or None (decided)."""
    manager = managers.get(req["user_id"])
    over_limit, awaiting = False, None
    if req["status"] == "pending":
        if manager and not req.get("manager_approved_at"):
            over_limit = bool(await approval_limits.over_limit(kind, limits.get(manager["manager_id"], approval_limits.NO_LIMITS), req))
            awaiting = "admin" if over_limit else "manager"
        else:
            awaiting = "admin"
    return {
        "awaiting": awaiting,
        "manager_name": manager["manager_name"] if manager else None,
        "manager_approved_by": req.get("manager_approved_by"),
        "over_manager_limit": over_limit,
    }


async def with_stages(kind: str, rows: list) -> list:
    """The rows as dicts, each with where it is in the approval."""
    managers, limits = await _approvers()
    return [{**r, **await _stage(kind, r, managers, limits)} for r in (rows or [])]


async def list_requests(kind: str, viewer: dict, status: str = None) -> list:
    """Superadmins and people ticked for approvals see everyone's requests; a reporting manager sees those of the people reporting to them."""
    table = KINDS[kind][0]
    is_admin, final = await scope(viewer)
    if not is_admin and viewer.get("role") != "manager" and not await has_reports(viewer["id"]):
        raise HTTPException(status_code=403, detail="You don't have access to approvals")
    conditions, args = [], []
    if status:
        conditions.append("status = %s")
        args.append(status)
    if not is_admin:
        mine_only = "user_id IN (SELECT id FROM users WHERE reporting_manager_id = %s)"
        args.append(viewer["id"])
        if kind == "leave" and viewer.get("stored_role") == "admin":
            mine_only = f"({mine_only} OR (leave_type IN (%s, %s, %s) AND user_id != %s))"
            args += [*ADMIN_LEAVE_TYPES, viewer["id"]]
        conditions.append(mine_only)
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    rows = await execute_query(f"SELECT * FROM {table}{where} ORDER BY created_at DESC", tuple(args) if args else None, fetch_all=True)
    result = await with_stages(kind, rows)
    mine = {r["id"] for r in (await execute_query("SELECT id FROM users WHERE reporting_manager_id = %s", (viewer["id"],), fetch_all=True) or [])}
    for d in result:
        as_manager = d["awaiting"] == "manager" and int(d["user_id"]) in mine
        row_final = final or admin_role_leave(kind, viewer, d)
        d["can_approve"] = (row_final and d["awaiting"] == "admin") or as_manager
        d["can_reject"] = d["status"] == "pending" and (row_final or (int(d["user_id"]) in mine and not d.get("manager_approved_at")))
        d["id"] = str(d["id"])
        d["user_id"] = str(d["user_id"])
    return result


async def review(kind: str, reviewer: dict, request_id: int, action: str) -> tuple:
    """Check the reviewer may act. Returns ``(request, final)``: when ``final`` is False the reporting
    manager's approval has been recorded and there is nothing more to do."""
    table, label = KINDS[kind]
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Invalid action")
    req = await execute_query(f"SELECT * FROM {table} WHERE id = %s", (request_id,), fetch_one=True)
    _, is_admin = await scope(reviewer)
    is_admin = is_admin or admin_role_leave(kind, reviewer, req)
    if not is_admin:
        member = req and await execute_query("SELECT reporting_manager_id FROM users WHERE id = %s", (req["user_id"],), fetch_one=True)
        if not member or member["reporting_manager_id"] != reviewer["id"] or req["user_id"] == reviewer["id"]:
            raise HTTPException(status_code=403, detail="Only the reporting manager or someone given final approval can review this")
    if not req:
        raise HTTPException(status_code=404, detail=f"{label} not found")
    if req["status"] != "pending":
        raise HTTPException(status_code=400, detail=f"{label} already processed")

    if is_admin:
        stage = await _stage(kind, req, *(await _approvers()))
        if action == "approve" and stage["awaiting"] == "manager":
            raise HTTPException(status_code=400, detail=f"Waiting for {stage['manager_name']} (reporting manager) to approve first")
        return req, True

    if req.get("manager_approved_at"):
        raise HTTPException(status_code=400, detail="Already approved by the reporting manager; waiting for an admin")
    if action == "reject":
        return req, True
    await approval_limits.check(kind, reviewer, req)
    await execute_query(
        f"UPDATE {table} SET manager_approved_by = %s, manager_approved_at = %s WHERE id = %s AND status = 'pending'",
        (reviewer["name"], datetime.now(timezone.utc).isoformat(), request_id)
    )
    return req, False


async def pending_count(kind: str, viewer: dict) -> int:
    """Requests waiting for this person: an admin's final step, or a reporting manager's first step."""
    table = KINDS[kind][0]
    if (await scope(viewer))[1]:
        rows = await execute_query(f"SELECT * FROM {table} WHERE status = 'pending'", fetch_all=True)
        return sum(r["awaiting"] == "admin" for r in await with_stages(kind, rows))
    rows = await execute_query(
        f"SELECT r.id FROM {table} r JOIN users u ON u.id = r.user_id "
        "WHERE r.status = 'pending' AND r.manager_approved_at IS NULL AND u.reporting_manager_id = %s", (viewer["id"],), fetch_all=True
    )
    waiting = {r["id"] for r in (rows or [])}
    if kind == "leave" and viewer.get("stored_role") == "admin":
        pending = await execute_query(f"SELECT * FROM {table} WHERE status = 'pending'", fetch_all=True)
        waiting |= {r["id"] for r in await with_stages(kind, pending) if r["awaiting"] == "admin" and admin_role_leave(kind, viewer, r)}
    return len(waiting)
