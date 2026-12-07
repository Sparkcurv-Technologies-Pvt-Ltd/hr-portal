"""Who may give the final decision on maternity, paternity and bereavement leave (no database)."""

from app.services.approval_flow import admin_role_leave

HR = {"id": 3, "role": "manager", "stored_role": "admin"}
LEAD = {"id": 5, "role": "manager", "stored_role": "manager"}


def test_admin_role_decides_these_three():
    for kind in ("maternity", "paternity", "bereavement"):
        assert admin_role_leave("leave", HR, {"user_id": 9, "leave_type": kind})
        assert not admin_role_leave("leave", LEAD, {"user_id": 9, "leave_type": kind})


def test_not_other_leave_or_own_request():
    assert not admin_role_leave("leave", HR, {"user_id": 9, "leave_type": "earned"})
    assert not admin_role_leave("wfh", HR, {"user_id": 9})
    assert not admin_role_leave("leave", HR, {"user_id": 3, "leave_type": "paternity"})
