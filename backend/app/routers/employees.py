"""Employees router (``/api/employees``): the full profile page of one employee."""

from datetime import datetime

import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.core.config import APP_TIMEZONE
from app.core.permissions import effective_module_permissions, has_permission
from app.core import vault_crypto
from app.core.security import get_current_user, is_superadmin
from app.db import execute_query
from app.services import biometric


employees_router = APIRouter(prefix="/employees")

PROFILE_COLUMNS = ("id, name, email, role, department, position, avatar_url, employee_code, date_of_birth, date_of_joining, shift, created_at, "
                   "reporting_manager_id, casual_leave, sick_leave, marriage_leave, earned_leave, loss_of_pay, permission_hours, basic_salary, "
                   "phone, personal_email, address, permanent_address, emergency_name, emergency_relation, emergency_phone, bank_name, ifsc, bank_account, pan, aadhaar")

CONTACT_FIELDS = ("phone", "personal_email", "address", "permanent_address", "emergency_name", "emergency_relation", "emergency_phone")
PRIVATE_PLAIN = ("bank_name", "ifsc")
PRIVATE_SECRET = ("bank_account", "pan", "aadhaar")      # stored encrypted with the vault key


async def _sections_for(viewer: dict, target_id: int) -> dict:
    """Which sections of ``target_id``'s profile this viewer may see: themselves and superadmins everything, others by Role Access ticks."""
    if viewer["id"] == target_id or is_superadmin(viewer):
        return {"details": True, "requests": True, "attendance": True, "salary": True, "private": True}
    perms = await effective_module_permissions(viewer)
    # Bank and ID details go with Create/Edit on Employees, the same tick that lets someone change them
    return {"details": has_permission(perms, "employees", "view"), "requests": False, "private": has_permission(perms, "employees", "edit"),
            "attendance": has_permission(perms, "attendance", "view"), "salary": has_permission(perms, "payroll", "view")}


async def _may_edit_others(viewer: dict) -> bool:
    """Superadmins, and people given Create/Edit on Employees in Role Access."""
    return is_superadmin(viewer) or has_permission(await effective_module_permissions(viewer), "employees", "edit")


def _reveal(token):
    try:
        return vault_crypto.decrypt(token) if token else ""
    except HTTPException:
        return ""          # key changed or missing: show empty rather than fail the whole page


def _clean(rows):
    out = []
    for r in rows or []:
        d = dict(r)
        d["id"] = str(d["id"]) if "id" in d else None
        out.append(d)
    return out


@employees_router.get("/{employee_id}/profile")
async def employee_profile(employee_id: str, request: Request):
    viewer = await get_current_user(request)
    target_id = viewer["id"] if employee_id == "me" else int(employee_id) if employee_id.isdigit() else 0
    sections = await _sections_for(viewer, target_id)
    if not any(sections.values()):
        raise HTTPException(status_code=403, detail="You don't have access to this profile")
    u = await execute_query(f"SELECT {PROFILE_COLUMNS} FROM users WHERE id = %s", (target_id,), fetch_one=True)
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found")

    manager = await execute_query("SELECT name FROM users WHERE id = %s", (u["reporting_manager_id"],), fetch_one=True) if u["reporting_manager_id"] else None
    result = {"sections": sections, "id": str(u["id"]), "name": u["name"], "email": u["email"], "role": u["role"], "avatar_url": u["avatar_url"],
              "department": u["department"], "position": u["position"], "employee_code": u["employee_code"]}
    if sections["details"]:
        result["details"] = {"date_of_birth": u["date_of_birth"], "date_of_joining": u["date_of_joining"], "shift": u["shift"] or None,
                             "reporting_manager": manager["name"] if manager else None, "reporting_manager_id": str(u["reporting_manager_id"]) if u["reporting_manager_id"] else None,
                             "created_at": u["created_at"]}
        result["contact"] = {k: u[k] for k in CONTACT_FIELDS}
    if sections["private"]:
        result["private"] = {**{k: u[k] for k in PRIVATE_PLAIN}, **{k: _reveal(u[k]) for k in PRIVATE_SECRET}}
    result["can_edit_contact"] = viewer["id"] == target_id or await _may_edit_others(viewer)
    result["can_edit_job"] = await _may_edit_others(viewer)

    if sections["requests"]:
        cols = "id, status, reason, created_at, manager_approved_by"
        result["leave"] = {
            "balances": {"sick": u["sick_leave"], "marriage": u["marriage_leave"], "earned": u["earned_leave"], "loss_of_pay": u["loss_of_pay"], "permission_hours": u["permission_hours"]},
            "leaves": _clean(await execute_query(f"SELECT {cols}, leave_type, start_date, end_date, days FROM leave_requests WHERE user_id = %s ORDER BY id DESC LIMIT 10", (target_id,), fetch_all=True)),
            "wfh": _clean(await execute_query(f"SELECT {cols}, date FROM wfh_requests WHERE user_id = %s ORDER BY id DESC LIMIT 10", (target_id,), fetch_all=True)),
            "permissions": _clean(await execute_query(f"SELECT {cols}, date, duration_minutes FROM permissions WHERE user_id = %s ORDER BY id DESC LIMIT 10", (target_id,), fetch_all=True)),
        }

    if sections["attendance"]:
        month = datetime.now(APP_TIMEZONE).strftime("%Y-%m")
        records = await execute_query("SELECT date, clock_in, clock_out, working_hours, is_short_day FROM attendance WHERE user_id = %s AND date LIKE %s ORDER BY date DESC",
                                      (target_id, month + "%"), fetch_all=True) or []
        days = []
        for r in records:
            days.append({"date": r["date"], "clock_in": r["clock_in"], "clock_out": r["clock_out"], "working_hours": r["working_hours"], "is_short_day": bool(r["is_short_day"])})
        punches = await biometric.user_days(u, month)
        result["attendance"] = {"month": month, "days": days, "present": len(days), "short_days": sum(1 for d in days if d["is_short_day"]), "biometric": punches}

    if sections["salary"]:
        slips = await execute_query("SELECT id, month, year, month_name, basic_salary, total_deductions, net_pay FROM payslips WHERE employee_id = %s ORDER BY year DESC, month DESC LIMIT 12",
                                    (target_id,), fetch_all=True)
        result["salary"] = {"basic_salary": u["basic_salary"], "payslips": _clean(slips)}
    return result


class ProfileUpdate(BaseModel):
    phone: Optional[str] = None
    personal_email: Optional[str] = None
    address: Optional[str] = None
    permanent_address: Optional[str] = None
    emergency_name: Optional[str] = None
    emergency_relation: Optional[str] = None
    emergency_phone: Optional[str] = None
    bank_name: Optional[str] = None
    ifsc: Optional[str] = None
    bank_account: Optional[str] = None
    pan: Optional[str] = None
    aadhaar: Optional[str] = None


_RULES = {
    "phone": (r"\+?[0-9][0-9 \-]{6,18}", "Phone must be 7 to 20 digits"),
    "emergency_phone": (r"\+?[0-9][0-9 \-]{6,18}", "Emergency phone must be 7 to 20 digits"),
    "personal_email": (r"[^@\s]+@[^@\s]+\.[^@\s]+", "Personal email is not valid"),
    "ifsc": (r"[A-Z]{4}0[A-Z0-9]{6}", "IFSC must look like SBIN0001234"),
    "bank_account": (r"[0-9]{6,20}", "Bank account must be 6 to 20 digits"),
    "pan": (r"[A-Z]{5}[0-9]{4}[A-Z]", "PAN must look like ABCDE1234F"),
    "aadhaar": (r"[0-9]{12}", "Aadhaar must be 12 digits"),
}
_UPPER = ("ifsc", "pan")


def clean_profile_update(data: dict) -> dict:
    """Trim and check each field; an empty value clears it."""
    out = {}
    for k, v in data.items():
        v = (v or "").strip()
        if k in _UPPER:
            v = v.upper()
        if k == "aadhaar":
            v = re.sub(r"[\s-]", "", v)
        if len(v) > 500:
            raise HTTPException(status_code=400, detail=f"{k.replace('_', ' ').capitalize()} is too long")
        if v and k in _RULES and not re.fullmatch(_RULES[k][0], v):
            raise HTTPException(status_code=400, detail=_RULES[k][1])
        out[k] = v or None
    return out


@employees_router.put("/{employee_id}/profile")
async def update_profile(employee_id: str, body: ProfileUpdate, request: Request):
    """Contact, emergency, bank and ID details: the employee themselves or an admin. Job details stay with admins (Employees page)."""
    viewer = await get_current_user(request)
    target_id = viewer["id"] if employee_id == "me" else int(employee_id) if employee_id.isdigit() else 0
    if viewer["id"] != target_id and not await _may_edit_others(viewer):
        raise HTTPException(status_code=403, detail="You can only edit your own profile")
    if not await execute_query("SELECT id FROM users WHERE id = %s", (target_id,), fetch_one=True):
        raise HTTPException(status_code=404, detail="Employee not found")
    data = clean_profile_update({k: v for k, v in body.model_dump().items() if k in body.model_fields_set})
    if not data:
        raise HTTPException(status_code=400, detail="Nothing to update")
    for k in PRIVATE_SECRET:
        if data.get(k):
            data[k] = vault_crypto.encrypt(data[k])
    await execute_query(f"UPDATE users SET {', '.join(f'{k} = %s' for k in data)} WHERE id = %s", (*data.values(), target_id))
    return {"message": "Profile updated"}
