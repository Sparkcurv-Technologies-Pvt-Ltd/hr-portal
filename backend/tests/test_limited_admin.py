"""An admin who is not a superadmin has no automatic access (no database needed)."""
import asyncio

from app.core import permissions
from app.core.security import apply_effective_role, is_superadmin
from app.services import approval_flow


def test_non_superadmin_admin_counts_as_manager():
    hr = apply_effective_role({"role": "admin", "email": "hr@sparkcurv.com"})
    assert hr["role"] == "manager" and hr["stored_role"] == "admin"
    assert not is_superadmin(hr)


def test_superadmin_keeps_admin_role():
    boss = apply_effective_role({"role": "admin", "email": "Arun@sparkcurv.com"})
    assert boss["role"] == "admin" and is_superadmin(boss)


def test_other_roles_unchanged():
    for role in ("manager", "employee"):
        assert apply_effective_role({"role": role, "email": "x@y.com"})["role"] == role


def test_only_superadmin_can_grant():
    boss = {"role": "admin", "email": "arun@sparkcurv.com"}
    hr = apply_effective_role({"role": "admin", "email": "hr@sparkcurv.com"})
    assert permissions.can_grant(boss, "admin") and permissions.can_grant(boss, "employee")
    assert not permissions.can_grant(hr, "employee")
    assert not permissions.can_grant(boss, "superboss")


def test_approval_scope_follows_the_approvals_grant(monkeypatch):
    async def grants(user):
        return {"approvals": {"view": True, "edit": False, "delete": False}} if user["id"] == 1 else {"approvals": {"view": True, "edit": True, "delete": False}} if user["id"] == 2 else {}
    monkeypatch.setattr(approval_flow, "effective_module_permissions", grants)
    boss = {"id": 9, "role": "admin", "email": "ponish.jino@sparkcurv.com"}
    assert asyncio.run(approval_flow.scope(boss)) == (True, True)
    assert asyncio.run(approval_flow.scope({"id": 1, "role": "manager", "email": "a@b.com"})) == (True, False)
    assert asyncio.run(approval_flow.scope({"id": 2, "role": "manager", "email": "a@b.com"})) == (True, True)
    assert asyncio.run(approval_flow.scope({"id": 3, "role": "manager", "email": "a@b.com"})) == (False, False)
