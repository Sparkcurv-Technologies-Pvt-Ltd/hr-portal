"""Only a superadmin gives or removes the Admin role (no database needed)."""
import pytest
from fastapi import HTTPException

from app.core.security import is_superadmin, require_superadmin_for_admin_role

SUPER = {"role": "admin", "email": "Arun@sparkcurv.com"}
PLAIN_ADMIN = {"role": "admin", "email": "someone@sparkcurv.com"}
GRANTED = {"role": "admin", "email": "hr@sparkcurv.com", "_granted": True}


def test_superadmins_include_the_directors():
    for e in ("ponish.jino@sparkcurv.com", "arun@sparkcurv.com", "jebin@sparkcurv.com", "jebin.s@sparkcurv.com"):
        assert is_superadmin({"role": "admin", "email": e})
    assert not is_superadmin({"role": "employee", "email": "arun@sparkcurv.com"})


def test_superadmin_may_promote_and_demote():
    require_superadmin_for_admin_role(SUPER, "employee", "admin")
    require_superadmin_for_admin_role(SUPER, "admin", "manager")


@pytest.mark.parametrize("editor", [PLAIN_ADMIN, GRANTED])
def test_others_may_not(editor):
    with pytest.raises(HTTPException):
        require_superadmin_for_admin_role(editor, "employee", "admin")
    with pytest.raises(HTTPException):
        require_superadmin_for_admin_role(editor, "admin", "employee")


def test_other_role_changes_and_no_change_are_fine():
    require_superadmin_for_admin_role(PLAIN_ADMIN, "employee", "manager")
    require_superadmin_for_admin_role(PLAIN_ADMIN, "admin", "admin")
    require_superadmin_for_admin_role(PLAIN_ADMIN, "admin", None)
