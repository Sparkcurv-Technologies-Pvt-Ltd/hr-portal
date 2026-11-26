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
            run(c, "DELETE FROM approval_limits WHERE user_id = %s", (uid,))
            for table in ("leave_requests", "wfh_requests", "permissions"):
                run(c, f"DELETE FROM {table} WHERE user_id = %s", (uid,))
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


def test_approval_limits(client):
    c = client
    admin = person(c, "admin")
    manager = person(c, "manager")
    member = person(c, manager=manager["id"])

    def leave(days):
        return run(c, "INSERT INTO leave_requests (user_id, user_name, user_email, leave_type, start_date, end_date, days, reason, status, created_at) VALUES (%s, %s, %s, 'casual', '2026-03-02', '2026-03-02', %s, 'x', 'pending', 'n')",
                   (member["id"], f"{TAG} m", member["email"], days), last_id=True)

    def wfh(date):
        return run(c, "INSERT INTO wfh_requests (user_id, user_name, user_email, date, reason, status, created_at) VALUES (%s, %s, %s, %s, 'x', 'pending', 'n')",
                   (member["id"], f"{TAG} m", member["email"], date), last_id=True)

    def hours(minutes):
        return run(c, "INSERT INTO permissions (user_id, user_name, user_email, date, duration_minutes, reason, status, created_at) VALUES (%s, %s, %s, '2026-03-03', %s, 'x', 'pending', 'n')",
                   (member["id"], f"{TAG} m", member["email"], minutes), last_id=True)

    as_(c, admin)
    url = f"/api/admin/employees/{manager['id']}/approval-limits"
    assert c.put(url, json={"leave_days": -1}).status_code == 422
    assert c.put(url, json={"leave_days": 3, "wfh_days": 1, "permission_hours": 2}).status_code == 200
    row = next(e for e in c.get("/api/admin/access-matrix").json()["employees"] if e["id"] == str(manager["id"]))
    assert row["approval_limits"] == {"leave_days": 3, "wfh_days": 1, "permission_hours": 2}

    as_(c, manager)
    assert c.put(url, json={}).status_code == 403                                   # cannot lift their own limit
    big, small = leave(4), leave(3)
    r = c.put(f"/api/admin/leave-requests/{big}?action=approve")
    assert r.status_code == 403 and "Ask an admin" in r.json()["detail"], r.text
    assert c.put(f"/api/admin/leave-requests/{small}?action=approve").status_code == 200
    first, second, april = wfh("2026-03-04"), wfh("2026-03-05"), wfh("2026-04-01")
    assert c.put(f"/api/admin/wfh-requests/{first}?action=approve").status_code == 200
    assert c.put(f"/api/admin/wfh-requests/{second}?action=approve").status_code == 403     # monthly limit used
    assert c.put(f"/api/admin/wfh-requests/{april}?action=approve").status_code == 200      # new month
    a, b = hours(60), hours(90)
    assert c.put(f"/api/admin/permissions/{a}?action=approve").status_code == 200
    assert c.put(f"/api/admin/permissions/{b}?action=approve").status_code == 403
    assert c.put(f"/api/admin/permissions/{b}?action=reject").status_code == 200            # rejecting is not limited

    as_(c, admin)                                                                           # admins have no limit
    assert c.put(f"/api/admin/leave-requests/{big}?action=approve").status_code == 200     # over the manager's limit: admin decides
    assert c.put(url, json={}).status_code == 200                                           # emptied = no limit
    as_(c, manager)
    assert c.put(f"/api/admin/wfh-requests/{second}?action=approve").status_code == 200


def test_leave_goes_to_manager_then_admin(client):
    c = client
    admin = person(c, "admin")
    manager = person(c, "manager")
    other_manager = person(c, "manager")
    member = person(c, manager=manager["id"])
    loner = person(c)                                       # no reporting manager
    ticked = person(c)

    def leave(who):
        return run(c, "INSERT INTO leave_requests (user_id, user_name, user_email, leave_type, start_date, end_date, days, reason, status, created_at) VALUES (%s, %s, %s, 'casual', '2026-03-09', '2026-03-09', 1, 'x', 'pending', 'n')",
                   (who["id"], f"{TAG} m", who["email"]), last_id=True)

    def listed():
        r = c.get("/api/admin/leave-requests")
        assert r.status_code == 200, r.text
        return {x["id"]: x for x in r.json()}

    def balance():
        return float(run(c, "SELECT casual_leave FROM users WHERE id = %s", (member["id"],), fetch_one=True)["casual_leave"])

    first, second, solo = leave(member), leave(member), leave(loner)
    grant(c, admin, ticked, {"leaves": {"view": True, "edit": True}})        # no longer a module: opens nothing
    assert c.get("/api/admin/leave-requests").status_code == 403
    assert c.put(f"/api/admin/leave-requests/{first}?action=approve").status_code == 403

    before = balance()
    as_(c, admin)
    assert listed()[str(first)]["awaiting"] == "manager" and not listed()[str(first)]["can_approve"]
    assert c.put(f"/api/admin/leave-requests/{first}?action=approve").status_code == 400
    assert c.put(f"/api/admin/leave-requests/{solo}?action=approve").status_code == 200

    as_(c, other_manager)
    assert str(first) not in listed()
    assert c.put(f"/api/admin/leave-requests/{first}?action=approve").status_code == 403

    as_(c, manager)
    assert str(solo) not in listed() and listed()[str(first)]["can_approve"]
    r = c.put(f"/api/admin/leave-requests/{first}?action=approve")
    assert r.status_code == 200 and "final approval" in r.json()["message"], r.text
    assert c.put(f"/api/admin/leave-requests/{first}?action=reject").status_code == 400     # now with the admin
    assert listed()[str(first)]["status"] == "pending" and balance() == before
    assert c.put(f"/api/admin/leave-requests/{second}?action=reject").status_code == 200    # a manager's rejection is final

    as_(c, member)
    mine = {x["id"]: x for x in c.get("/api/leave/my-requests").json()}
    assert mine[str(first)]["awaiting"] == "admin" and mine[str(second)]["status"] == "rejected"

    as_(c, admin)
    assert listed()[str(first)]["can_approve"]
    assert c.put(f"/api/admin/leave-requests/{first}?action=approve").status_code == 200
    assert listed()[str(first)]["status"] == "approved" and balance() == before - 1


def test_wfh_and_permission_take_two_steps_with_any_role_as_manager(client):
    c = client
    admin = person(c, "admin")
    lead = person(c)                                        # Employee role, chosen as reporting manager
    member = person(c, manager=lead["id"])
    wfh = run(c, "INSERT INTO wfh_requests (user_id, user_name, user_email, date, reason, status, created_at) VALUES (%s, %s, %s, '2026-05-04', 'x', 'pending', 'n')",
              (member["id"], f"{TAG} m", member["email"]), last_id=True)
    perm = run(c, "INSERT INTO permissions (user_id, user_name, user_email, date, duration_minutes, reason, status, created_at) VALUES (%s, %s, %s, '2026-05-04', 30, 'x', 'pending', 'n')",
               (member["id"], f"{TAG} m", member["email"]), last_id=True)
    urls = {"wfh-requests": wfh, "permissions": perm}

    as_(c, admin)
    for path, rid in urls.items():
        assert c.put(f"/api/admin/{path}/{rid}?action=approve").status_code == 400, path

    as_(c, lead)
    assert c.get("/api/auth/me").json()["has_reports"] is True
    for path, rid in urls.items():
        mine = c.get(f"/api/admin/{path}").json()
        assert [x["id"] for x in mine] == [str(rid)] and mine[0]["can_approve"], path
        assert c.put(f"/api/admin/{path}/{rid}?action=approve").status_code == 200, path
        assert c.get(f"/api/admin/{path}").json()[0]["status"] == "pending"
    assert c.get("/api/admin/change-requests").status_code == 200
    assert c.get("/api/admin/employees").status_code == 403              # approving opens nothing else

    as_(c, member)
    assert c.get("/api/wfh/my-requests").json()[0]["awaiting"] == "admin"
    assert c.get("/api/admin/wfh-requests").status_code == 403
    assert c.put(f"/api/admin/wfh-requests/{wfh}?action=approve").status_code == 403   # not their own

    as_(c, admin)
    for path, rid in urls.items():
        assert c.put(f"/api/admin/{path}/{rid}?action=approve").status_code == 200, path


def test_reporting_manager_is_required_and_assignable_in_bulk(client):
    c = client
    admin = person(c, "admin")
    boss = person(c)
    one, two = person(c), person(c)
    as_(c, admin)
    new = {"email": f"{TAG}-{uuid.uuid4().hex[:8]}@example.com", "password": PASSWORD, "name": f"{TAG} new", "role": "employee", "department": "QA", "position": "QA"}
    assert c.post("/api/admin/employees", json=new).status_code == 400
    r = c.post("/api/admin/employees", json={**new, "reporting_manager_id": boss["id"]})
    assert r.status_code == 200, r.text
    assert c.put(f"/api/admin/employees/{one['id']}", json={"reporting_manager_id": None}).status_code == 400
    assert c.put(f"/api/admin/employees/{one['id']}", json={"reporting_manager_id": one["id"]}).status_code == 400
    r = c.put("/api/admin/employees/reporting-manager", json={"manager_id": boss["id"], "employee_ids": [one["id"], two["id"], boss["id"], admin["id"]]})
    assert r.status_code == 200 and r.json()["updated"] == 2, r.text
    as_(c, one)
    assert c.put("/api/admin/employees/reporting-manager", json={"manager_id": one["id"], "employee_ids": [two["id"]]}).status_code == 403
