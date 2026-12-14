"""Per-employee module permissions (View / Edit / Delete, plus the "approvals" module), granted by superadmins.

Superadmins always have full access. Admins (who are not superadmins), managers and employees get management access only
from grants a superadmin made for them individually, nothing by default. Module keys match the admin panel tabs and
``frontend/src/lib/permissions.js``.
"""

from fastapi import HTTPException, Request

from app.core.config import SUPERADMIN_EMAILS
from app.core.security import get_current_user, is_superadmin
from app.db import execute_query


MODULES = [
    "employees", "payroll", "finance",
    "change-requests", "attendance", "org-chart", "policy", "holidays", "projects", "sales", "accounts",
    "vault", "approvals", "support",
]
# Modules with their own page (or no page, like approvals) outside the Management panel: a grant on them doesn't open employee data or the panel
OWN_PAGE_MODULES = ("projects", "sales", "accounts", "vault", "approvals", "support")
ACTIONS = ("view", "edit", "delete")


async def admin_ids() -> list:
    rows = await execute_query("SELECT id FROM users WHERE role = 'admin'", fetch_all=True)
    return [r["id"] for r in (rows or [])]


async def superadmin_ids() -> list:
    """Accounts whose Role Access grants count: only superadmins decide who can view, edit, delete and approve."""
    marks = ", ".join(["%s"] * len(SUPERADMIN_EMAILS))
    if not SUPERADMIN_EMAILS:
        return []
    rows = await execute_query(f"SELECT id FROM users WHERE role = 'admin' AND LOWER(email) IN ({marks})", tuple(sorted(SUPERADMIN_EMAILS)), fetch_all=True)
    return [r["id"] for r in (rows or [])]


def is_super_email(email: str) -> bool:
    return (email or "").lower() in SUPERADMIN_EMAILS


async def get_module_permissions(user_id: int, granted_by_in: list = None) -> dict:
    """``{module: {"view": bool, "edit": bool, "delete": bool}}`` for one user (only modules with a row).
    ``granted_by_in`` limits it to grants made by those users."""
    if granted_by_in is not None and not granted_by_in:
        return {}
    query = "SELECT module, can_view, can_edit, can_delete FROM user_permissions WHERE user_id = %s"
    args = [int(user_id)]
    if granted_by_in is not None:
        query += f" AND granted_by IN ({', '.join(['%s'] * len(granted_by_in))})"
        args += list(granted_by_in)
    rows = await execute_query(query, tuple(args), fetch_all=True)
    return {
        r["module"]: {"view": bool(r["can_view"]), "edit": bool(r["can_edit"]), "delete": bool(r["can_delete"])}
        for r in (rows or [])
    }


# Roles that can be granted management-panel modules (superadmins already have everything). An admin who is not
# a superadmin counts as "manager" in a request (see security.apply_effective_role), so the stored "admin" role is grantable too.
GRANTABLE_ROLES = ("manager", "employee", "admin")


def can_grant(granter: dict, target_role: str) -> bool:
    """Only a superadmin gives access: to admins, managers and employees."""
    return target_role in GRANTABLE_ROLES and is_superadmin(granter) and not granter.get("_granted")


async def effective_module_permissions(user: dict) -> dict:
    """Grants that apply to this user: only those a superadmin made. Superadmins need none."""
    if is_superadmin(user) or user.get("role") not in GRANTABLE_ROLES:
        return {}
    return await get_module_permissions(user["id"], granted_by_in=await superadmin_ids())


def has_permission(perms: dict, module: str, action: str) -> bool:
    """Edit or delete implies view."""
    p = perms.get(module)
    if not p:
        return False
    if action == "view":
        return p["view"] or p["edit"] or p["delete"]
    return p[action]


def _granted_scope(user: dict) -> dict:
    # Granted users act company-wide (like an admin) for this request, so handlers that
    # narrow managers to their direct reports don't apply that filter to them.
    # `_granted` lets sensitive handlers still refuse admin-only operations (e.g. promoting to admin).
    return {**user, "role": "admin", "_granted": True}


def forbid_granted_on_admin(user: dict, target: dict = None, new_role: str = None) -> None:
    """Granted (non-admin) users may not touch admin accounts or hand out the admin role."""
    if not user.get("_granted"):
        return
    if (target and target.get("role") == "admin") or new_role == "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage admin accounts")


async def module_flags(user: dict, module: str) -> dict:
    """What one user may do on one module: admins everything, others only what an admin granted."""
    if is_superadmin(user):
        return {a: True for a in ACTIONS}
    perms = await effective_module_permissions(user)
    return {a: has_permission(perms, module, a) for a in ACTIONS}


async def require_permission(request: Request, module: str, action: str = "view", allow_manager: bool = False) -> dict:
    """Admin, or a user granted ``action`` on ``module``.

    ``allow_manager`` keeps the existing team-scoped access managers had to this endpoint.
    """
    user = await get_current_user(request)
    if is_superadmin(user):
        return user
    if has_permission(await effective_module_permissions(user), module, action):
        return _granted_scope(user)
    if allow_manager and user.get("role") == "manager":
        return user
    raise HTTPException(status_code=403, detail=f"You don't have {action} access to {module}")


async def require_any_view(request: Request, allow_manager: bool = False) -> dict:
    """Admin, or a user with view access to at least one module (shared lookups like the employee list)."""
    user = await get_current_user(request)
    if is_superadmin(user):
        return user
    perms = await effective_module_permissions(user)
    if any(has_permission(perms, m, "view") for m in MODULES if m not in OWN_PAGE_MODULES):
        return _granted_scope(user)
    if allow_manager and user.get("role") == "manager":
        return user
    raise HTTPException(status_code=403, detail="Access denied")
