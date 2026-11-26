"""No one sees another person's records unless that module is ticked for them in Role Access."""
import os
import uuid

os.environ["REMINDERS_ENABLED"] = "false"
os.environ["CLIENT_MGMT_REMINDERS_ENABLED"] = "false"

import pytest
from fastapi.testclient import TestClient

import app.core.email as email_core  # noqa: E402
from app.core.security import hash_password
from app.db import execute_query
from server import app

TAG, PASSWORD = "zzaccess", "Pw12345!"


def run(c, sql, args=(), **kw):
    return c.portal.call(lambda: execute_query(sql, args, **kw))


@pytest.fixture(scope="module")
def client():
    email_core._send_email = lambda *a, **k: None
    with TestClient(app) as c:
        yield c
        ids = [r["id"] for r in run(c, f"SELECT id FROM users WHERE email LIKE '{TAG}-%%@example.com'", fetch_all=True) or []]
        for uid in ids:
            run(c, "DELETE FROM payslips WHERE employee_id = %s", (uid,))
            run(c, "DELETE FROM user_permissions WHERE user_id = %s", (uid,))
        for uid in ids:
            run(c, "UPDATE users SET reporting_manager_id = NULL WHERE reporting_manager_id = %s", (uid,))
            run(c, "DELETE FROM users WHERE id = %s", (uid,))


def person(c, role="employee", manager=None):
    email = f"{TAG}-{uuid.uuid4().hex[:8]}@example.com"
    uid = run(c, "INSERT INTO users (email, password_hash, name, role, basic_salary, reporting_manager_id, created_at) VALUES (%s, %s, %s, %s, 50000, %s, %s)",
              (email, hash_password(PASSWORD), f"{TAG} {role}", role, manager, "2026-01-01T00:00:00+00:00"), last_id=True)
    return {"id": uid, "email": email}


def as_(c, who):
    c.cookies.clear()
    r = c.post("/api/auth/login", json={"email": who["email"], "password": PASSWORD})
    assert r.status_code == 200, r.text


def grant(c, admin, who, perms):
    as_(c, admin)
    r = c.put(f"/api/admin/employees/{who['id']}/permissions", json=perms)
    assert r.status_code == 200, r.text
    as_(c, who)


def rows(c):
    r = c.get("/api/admin/employees")
    assert r.status_code == 200, r.text
    return {e["id"]: e for e in r.json()}


def test_records_stay_private_without_a_tick(client):
    c = client
    admin = person(c, "admin")
    manager = person(c, "manager")
    member = person(c, manager=manager["id"])
    stranger = person(c)
    emp = person(c)
    slip = run(c, "INSERT INTO payslips (employee_id, employee_name, month, year, basic_salary, total_deductions, net_pay, deduction_details, created_at) VALUES (%s, %s, 1, 2026, 50000, 0, 50000, '[]', %s)",
               (stranger["id"], f"{TAG} stranger", "2026-01-31"), last_id=True)

    as_(c, emp)                                                     # employee, nothing ticked
    for path in ("employees", "payslips", "attendance", "leave-requests", "payroll/summary", f"deductions/{stranger['id']}", "attendance/heatmap"):
        assert c.get(f"/api/admin/{path}").status_code == 403, path
    assert c.get(f"/api/payslip/download/{slip}").status_code == 403

    as_(c, manager)                                                 # manager, nothing ticked
    seen = rows(c)
    assert "basic_salary" not in seen[str(stranger["id"])] and "casual_leave" not in seen[str(stranger["id"])]
    assert "basic_salary" not in seen[str(member["id"])] and "casual_leave" in seen[str(member["id"])]
    assert seen[str(manager["id"])]["basic_salary"] == 50000        # their own
    for path in ("payroll/summary", f"deductions/{stranger['id']}", "payslips"):
        assert c.get(f"/api/admin/{path}").status_code == 403, path
    assert c.get(f"/api/payslip/download/{slip}").status_code == 403
    heat = {e["employee_id"] for e in c.get("/api/admin/attendance/heatmap").json()["employees"]}
    assert heat == {str(member["id"])}

    grant(c, admin, emp, {"holidays": {"view": True}})              # an unrelated tick opens no one's records
    other = rows(c)[str(stranger["id"])]
    assert not {"basic_salary", "casual_leave", "date_of_birth", "shift"} & set(other)

    grant(c, admin, emp, {"payroll": {"view": True}})
    assert rows(c)[str(stranger["id"])]["basic_salary"] == 50000
    assert c.get(f"/api/payslip/download/{slip}").status_code == 200
    assert c.get("/api/admin/attendance").status_code == 403        # only the ticked module

    as_(c, manager)                                                 # the tick was for one person only
    assert "basic_salary" not in rows(c)[str(stranger["id"])]


def test_manager_cannot_review_another_team(client):
    c = client
    manager = person(c, "manager")
    stranger = person(c)
    wfh = run(c, "INSERT INTO wfh_requests (user_id, user_name, user_email, date, reason, status, created_at) VALUES (%s, %s, %s, '2026-01-05', 'x', 'pending', 'n')",
              (stranger["id"], f"{TAG} stranger", stranger["email"]), last_id=True)
    try:
        as_(c, manager)
        assert c.put(f"/api/admin/wfh-requests/{wfh}?action=approve").status_code == 403
    finally:
        run(c, "DELETE FROM wfh_requests WHERE id = %s", (wfh,))
