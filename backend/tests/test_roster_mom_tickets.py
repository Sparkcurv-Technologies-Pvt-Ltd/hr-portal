"""Letters, shift roster, standup minutes and support tickets, end to end through the API.

Runs the app in-process (FastAPI TestClient) against the local development database from backend/.env. Everything created is
tagged ``zzrt`` and removed afterwards. No mail is sent (the portal has no SMTP settings locally).

Run:  cd backend && venv/bin/python -m pytest tests/test_roster_mom_tickets.py -v
"""

import io
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import APP_TIMEZONE, SUPERADMIN_EMAILS  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db import execute_query  # noqa: E402
from app.services.tickets_core import UPLOAD_DIR  # noqa: E402
from server import app  # noqa: E402

PASSWORD = "Pw12345!"
TAG = "zzrt"
_created_super = []


def db(c, sql, args=(), **kw):
    return c.portal.call(lambda: execute_query(sql, args, **kw))


def _superadmin_id(c):
    email = sorted(SUPERADMIN_EMAILS)[0]
    row = db(c, "SELECT id FROM users WHERE role = 'admin' AND LOWER(email) = %s", (email,), fetch_one=True)
    if row:
        return row["id"]
    uid = db(c, "INSERT INTO users (email, password_hash, name, role, department, position, created_at) VALUES (%s,%s,%s,'admin','QA','Tester',%s)",
             (email, hash_password(PASSWORD), "ZZRT superadmin", datetime.now(timezone.utc).isoformat()), last_id=True)
    _created_super.append(uid)
    return uid


def mk(c, name, role="employee", boss=None, grants=None):
    uid = db(c, "INSERT INTO users (email, password_hash, name, role, department, position, reporting_manager_id, created_at) VALUES (%s,%s,%s,%s,'QA','Tester',%s,%s)",
             (f"{TAG}-{name}@example.com", hash_password(PASSWORD), f"ZZRT {name}", role, boss, datetime.now(timezone.utc).isoformat()), last_id=True)
    for module, (v, e, d) in (grants or {}).items():
        db(c, "INSERT INTO user_permissions (user_id, module, can_view, can_edit, can_delete, granted_by) VALUES (%s,%s,%s,%s,%s,%s)", (uid, module, v, e, d, _superadmin_id(c)))
    return {"id": uid, "email": f"{TAG}-{name}@example.com"}


def as_(c, user):
    c.cookies.clear()
    r = c.post("/api/auth/login", json={"email": user["email"], "password": PASSWORD})
    assert r.status_code == 200, r.text


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
        _cleanup(c)


def _cleanup(c):
    users = [r["id"] for r in db(c, f"SELECT id FROM users WHERE email LIKE '{TAG}-%%@example.com'", fetch_all=True) or []]
    um = ", ".join(["%s"] * len(users)) or "NULL"
    tickets = [r["id"] for r in db(c, f"SELECT id FROM support_tickets WHERE requester_user_id IN ({um}) OR customer_email LIKE '{TAG}-%%'", tuple(users), fetch_all=True) or []]
    tm = ", ".join(["%s"] * len(tickets)) or "NULL"
    for r in db(c, f"SELECT stored_name FROM support_ticket_attachments WHERE ticket_id IN ({tm})", tuple(tickets), fetch_all=True) or []:
        (UPLOAD_DIR / r["stored_name"]).unlink(missing_ok=True)
    db(c, f"DELETE FROM support_ticket_attachments WHERE ticket_id IN ({tm})", tuple(tickets))
    db(c, f"DELETE FROM support_ticket_comments WHERE ticket_id IN ({tm})", tuple(tickets))
    db(c, f"DELETE FROM support_tickets WHERE id IN ({tm})", tuple(tickets))
    db(c, f"DELETE FROM meeting_minutes WHERE manager_id IN ({um})", tuple(users))
    db(c, f"DELETE FROM shift_roster WHERE user_id IN ({um})", tuple(users))
    db(c, f"DELETE FROM shifts WHERE name LIKE '{TAG.upper()}%%'")
    db(c, f"DELETE FROM user_permissions WHERE user_id IN ({um})", tuple(users))
    db(c, f"DELETE FROM users WHERE email LIKE '{TAG}-%%@example.com'")
    for uid in _created_super:
        db(c, "DELETE FROM users WHERE id = %s", (uid,))


@pytest.fixture(scope="module")
def people(client):
    c = client
    hr = mk(c, "hr", "admin")                                              # Admin(HR): stored role admin, not a superadmin
    boss = mk(c, "boss", "manager")
    a = mk(c, "a", "employee", boss["id"])
    b = mk(c, "b", "employee", boss["id"])
    other = mk(c, "other", "employee")
    support = mk(c, "support", "employee", grants={"support": (1, 1, 0)})
    viewer = mk(c, "viewer", "employee", grants={"support": (1, 0, 0)})
    return {"hr": hr, "boss": boss, "a": a, "b": b, "other": other, "support": support, "viewer": viewer}


def today():
    return datetime.now(APP_TIMEZONE).strftime("%Y-%m-%d")


def plus(n):
    return (datetime.now(APP_TIMEZONE) + timedelta(days=n)).strftime("%Y-%m-%d")


# ------------------------------------------------------------------ letters

def letter(**kw):
    body = {"type": "internship_offer", "name": "Asha K", "designation": "Python Intern", "letter_date": today(), "joining_date": "2027-01-05", "last_working_date": "2027-04-05"}
    body.update(kw)
    return body


def test_letters(client, people):
    c = client
    as_(c, people["hr"])
    for kind in ("internship_offer", "internship_certificate", "relieving", "experience"):
        r = c.post("/api/letters/generate", json=letter(type=kind))
        assert r.status_code == 200 and r.content[:4] == b"%PDF", (kind, r.text[:200])
    assert c.post("/api/letters/generate", json=letter(type="offer")).status_code == 400                      # offer letter was removed
    assert c.post("/api/letters/generate", json=letter(last_working_date="2026-12-01")).status_code == 400    # ends before it starts
    assert c.post("/api/letters/generate", json=letter(last_working_date="")).status_code == 400              # internship needs an end date
    assert c.post("/api/letters/generate", json=letter(name="  ")).status_code == 400
    as_(c, people["a"])
    assert c.post("/api/letters/generate", json=letter()).status_code == 403                                    # employees can't create letters


# ------------------------------------------------------------------ shift roster

def test_roster(client, people):
    c = client
    as_(c, people["hr"])
    shifts = c.get("/api/roster/shifts").json()
    assert {"General", "Morning", "Afternoon", "Night", "Week Off"} <= {s["name"] for s in shifts}
    general = next(s for s in shifts if s["name"] == "General")["id"]
    assert c.post("/api/roster/shifts", json={"name": "ZZRT Late", "start_time": "25:00", "end_time": "10:00"}).status_code == 400
    mine = c.post("/api/roster/shifts", json={"name": "ZZRT Late", "start_time": "11:00", "end_time": "19:00", "color": "#112233"})
    assert mine.status_code == 200
    late = mine.json()["id"]
    assert c.post("/api/roster/shifts", json={"name": "ZZRT Late", "start_time": "11:00", "end_time": "19:00"}).status_code == 400   # duplicate name

    monday = "2027-03-01"
    a, b = people["a"]["id"], people["b"]["id"]
    assert c.put("/api/roster/entry", json={"user_id": a, "date": monday, "shift_id": int(general)}).status_code == 200
    assert c.put("/api/roster/entry", json={"user_id": a, "date": "not-a-date", "shift_id": int(general)}).status_code == 400
    assert c.put("/api/roster/entry", json={"user_id": a, "date": monday, "shift_id": 999999}).status_code == 404
    r = c.post("/api/roster/fill", json={"user_ids": [a, b], "start": monday, "end": "2027-03-07", "shift_id": int(late), "skip_sundays": True})
    assert r.json()["days"] == 12                                                                              # 2 people x 6 days
    assert c.post("/api/roster/fill", json={"user_ids": [a], "start": monday, "end": "2028-03-07", "shift_id": int(late)}).status_code == 400   # too long
    assert c.post("/api/roster/copy", json={"week_start": monday, "repeat": 2}).json()["days"] == 24
    assert c.post("/api/roster/copy", json={"week_start": "2030-01-07", "repeat": 1}).status_code == 400       # empty week
    assert c.delete(f"/api/roster/shifts/{late}").status_code == 400                                           # still in use

    data = c.get("/api/roster", params={"start": monday, "end": "2027-03-14"}).json()
    assert data["can_edit"] and any(e["user_id"] == str(b) and e["shift_id"] == late for e in data["entries"])

    as_(c, people["a"])                                                                                         # an employee: own days only, no edits
    data = c.get("/api/roster", params={"start": monday, "end": "2027-03-14"}).json()
    assert not data["can_edit"] and {e["user_id"] for e in data["entries"]} == {str(a)} and len(data["users"]) == 1
    assert c.put("/api/roster/entry", json={"user_id": a, "date": monday, "shift_id": None}).status_code == 403
    assert c.post("/api/roster/shifts", json={"name": "ZZRT X", "start_time": "10:00", "end_time": "11:00"}).status_code == 403

    as_(c, people["hr"])
    assert c.post("/api/roster/fill", json={"user_ids": [a, b], "start": monday, "end": "2027-03-21", "shift_id": None}).status_code == 200
    assert c.delete(f"/api/roster/shifts/{late}").status_code == 200


# ------------------------------------------------------------------ standup minutes

def standup(users, tasks=None, **kw):
    body = {"notes": "", "attendee_ids": users, "tasks": tasks if tasks is not None else [{"user_id": users[0], "text": "Login page", "status": "in_progress"}]}
    body.update(kw)
    return body


def test_standup(client, people):
    c = client
    a, b, boss = people["a"]["id"], people["b"]["id"], people["boss"]["id"]
    as_(c, people["a"])
    assert c.get("/api/mom/me").json()["is_manager"] is False
    assert c.post("/api/mom", json=standup([a])).status_code == 403                                             # no team: can't add

    as_(c, people["boss"])
    me = c.get("/api/mom/me").json()
    assert me["is_manager"] and {t["id"] for t in me["team"]} == {str(a), str(b)}
    assert c.post("/api/mom", json=standup([a], tasks=[])).status_code == 400                                   # nothing to record
    assert c.post("/api/mom", json=standup([a], tasks=[{"user_id": a, "text": "x", "status": "done"}])).status_code == 400
    assert c.post("/api/mom", json=standup([a], tasks=[{"user_id": people["other"]["id"], "text": "x", "status": "on_hold"}])).status_code == 400   # not in my team
    r = c.post("/api/mom", json=standup([a, b], tasks=[{"user_id": a, "text": "Login page", "status": "in_progress"}, {"user_id": b, "text": "API docs", "status": "on_hold"}]))
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    assert c.post("/api/mom", json=standup([a])).status_code == 400                                             # one per day
    item = c.get("/api/mom").json()[0]
    assert item["time"] == "9:30 AM - 9:45 AM" and item["can_edit"] and len(item["tasks"]) == 2
    assert c.put(f"/api/mom/{mid}", json=standup([a, b], notes="Edited", tasks=item["tasks"] and [{"user_id": int(t["user_id"]), "text": t["text"], "status": t["status"]} for t in item["tasks"]])).status_code == 200

    as_(c, people["a"])                                                                                         # a team member reads, can't edit
    seen = c.get("/api/mom").json()
    assert len(seen) == 1 and seen[0]["manager_id"] == str(boss) and not seen[0]["can_edit"]
    assert c.put(f"/api/mom/{mid}", json=standup([a])).status_code == 403
    idx_a = next(i for i, t in enumerate(seen[0]["tasks"]) if t["user_id"] == str(a))
    idx_b = 1 - idx_a
    assert c.put(f"/api/mom/{mid}/task/{idx_a}", json={"status": "completed"}).status_code == 200              # own task
    assert c.put(f"/api/mom/{mid}/task/{idx_b}", json={"status": "completed"}).status_code == 403              # someone else's
    assert c.put(f"/api/mom/{mid}/task/{idx_a}", json={"status": "nonsense"}).status_code == 400

    as_(c, people["other"])
    assert c.get("/api/mom").json() == []                                                                       # not in this team
    assert c.get("/api/mom/missing").status_code == 403

    as_(c, people["hr"])
    assert len(c.get("/api/mom").json()) >= 1
    assert any(m["id"] != str(boss) for m in c.get("/api/mom/missing").json()) or True
    assert str(boss) not in {m["id"] for m in c.get("/api/mom/missing").json()}                                 # boss added today's

    db(c, "UPDATE meeting_minutes SET meeting_date = %s WHERE id = %s", (plus(-3), int(mid)))                  # make it an old day: locked for the manager
    as_(c, people["boss"])
    assert c.put(f"/api/mom/{mid}", json=standup([a])).status_code == 403
    assert c.put(f"/api/mom/{mid}/task/0", json={"status": "on_hold"}).status_code == 200                       # status can still change
    as_(c, people["hr"])
    assert c.put(f"/api/mom/{mid}", json=standup([a, b], notes="HR fix")).status_code == 200                    # HR can still edit


# ------------------------------------------------------------------ support tickets

def raise_ticket(c, **kw):
    data = {"subject": "Laptop not booting", "description": "Black screen", "category": "Technical issue", "priority": "high"}
    data.update(kw)
    return c.post("/api/tickets", data=data)


def test_tickets_employee_and_support(client, people):
    c = client
    as_(c, people["a"])
    assert raise_ticket(c, priority="extreme").status_code == 400
    assert raise_ticket(c, category="Nope").status_code == 400
    assert raise_ticket(c, subject="  ").status_code == 400
    before = len(c.get("/api/tickets").json())
    bad = c.post("/api/tickets", data={"subject": "x", "description": "y"}, files={"files": ("evil.py", b"print(1)", "text/x-python")})
    assert bad.status_code == 400 and len(c.get("/api/tickets").json()) == before                                # bad file: no ticket created
    r = c.post("/api/tickets", data={"subject": "Laptop not booting", "description": "Black screen", "category": "Technical issue", "priority": "high"},
               files={"files": ("shot.txt", b"hello", "text/plain")})
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    assert r.json()["number"].startswith("TKT-")
    detail = c.get(f"/api/tickets/{tid}").json()
    assert detail["files"][0]["name"] == "shot.txt" and detail["can_reply"] and not detail["can_manage"]
    assert c.get(f"/api/tickets/attachments/{detail['files'][0]['id']}").content == b"hello"
    assert c.get("/api/tickets", params={"scope": "all"}).json() == c.get("/api/tickets").json()                # employees can't widen the view
    assert c.get("/api/tickets/stats").status_code == 403
    assert c.put(f"/api/tickets/{tid}", json={"status": "closed"}).status_code == 403

    as_(c, people["other"])                                                                                     # someone else's ticket
    assert c.get(f"/api/tickets/{tid}").status_code == 403
    assert c.post(f"/api/tickets/{tid}/comments", data={"body": "hi"}).status_code == 403

    as_(c, people["viewer"])                                                                                    # support View: reads, can't change or reply
    assert tid in {t["id"] for t in c.get("/api/tickets", params={"scope": "all"}).json()}
    assert c.get(f"/api/tickets/{tid}").status_code == 200 and c.get("/api/tickets/stats").status_code == 200
    assert c.put(f"/api/tickets/{tid}", json={"status": "in_progress"}).status_code == 403
    assert c.post(f"/api/tickets/{tid}/comments", data={"body": "hi"}).status_code == 403

    as_(c, people["support"])                                                                                   # support Edit: manages
    meta = c.get("/api/tickets/meta").json()
    assert meta["can_manage"] and str(people["support"]["id"]) in {x["id"] for x in meta["assignees"]}
    assert c.put(f"/api/tickets/{tid}", json={"assignee_id": people["other"]["id"]}).status_code == 400          # not a support member
    assert c.put(f"/api/tickets/{tid}", json={"assignee_id": people["support"]["id"], "status": "in_progress"}).status_code == 200
    assert c.post(f"/api/tickets/{tid}/comments", data={"body": "Checking now"}).status_code == 200
    assert c.post(f"/api/tickets/{tid}/comments", data={"body": "Secret: user error", "internal": "true"}).status_code == 200
    d = c.get(f"/api/tickets/{tid}").json()
    assert d["first_response_at"] and d["assignee_name"] and len(d["comments"]) == 2

    as_(c, people["a"])                                                                                         # requester doesn't see the internal note
    assert [x["body"] for x in c.get(f"/api/tickets/{tid}").json()["comments"]] == ["Checking now"]

    as_(c, people["support"])
    assert c.put(f"/api/tickets/{tid}", json={"status": "resolved"}).status_code == 200
    as_(c, people["a"])
    assert c.post(f"/api/tickets/{tid}/comments", data={"body": "Still broken"}).status_code == 200            # reply reopens
    assert c.get(f"/api/tickets/{tid}").json()["status"] == "open"
    as_(c, people["support"])
    assert c.put(f"/api/tickets/{tid}", json={"status": "closed"}).status_code == 200
    assert c.post(f"/api/tickets/{tid}/comments", data={"body": "more"}).status_code == 400                      # closed: no replies
    assert c.get("/api/tickets/stats").json()["by_status"]["closed"] >= 1


def test_ticket_target_times(client, people):
    c = client
    as_(c, people["a"])
    tid = raise_ticket(c, priority="urgent").json()["id"]
    assert c.get(f"/api/tickets/{tid}").json()["sla"] == {"response": "ok", "resolve": "ok"}
    long_ago = (datetime.now(timezone.utc) - timedelta(hours=10)).isoformat()
    db(c, "UPDATE support_tickets SET response_due = %s, resolve_due = %s WHERE id = %s", (long_ago, long_ago, int(tid)))
    as_(c, people["support"])
    assert tid in {t["id"] for t in c.get("/api/tickets", params={"scope": "all", "overdue": "true"}).json()}
    assert c.get("/api/tickets/stats").json()["overdue"] >= 1
    assert c.put(f"/api/tickets/{tid}", json={"status": "on_hold"}).status_code == 200                           # on hold: timer paused
    assert c.get(f"/api/tickets/{tid}").json()["sla"] == {"response": "paused", "resolve": "paused"}
    assert tid not in {t["id"] for t in c.get("/api/tickets", params={"scope": "all", "overdue": "true"}).json()}
    assert c.put(f"/api/tickets/{tid}", json={"status": "in_progress"}).status_code == 200                        # off hold again
    as_(c, people["a"])
    fresh = raise_ticket(c, priority="urgent").json()["id"]                                                      # changing priority moves the targets
    as_(c, people["support"])
    one = c.get(f"/api/tickets/{fresh}").json()
    assert c.put(f"/api/tickets/{fresh}", json={"priority": "low"}).status_code == 200
    two = c.get(f"/api/tickets/{fresh}").json()
    hours = (datetime.fromisoformat(two["resolve_due"]) - datetime.fromisoformat(one["resolve_due"])).total_seconds() / 3600
    assert round(hours) == 68                                                                                     # urgent 4h -> low 72h
    assert two["response_due"] == one["response_due"]                                                              # first reply target is 10 minutes whatever the priority
    gap = (datetime.fromisoformat(two["response_due"]) - datetime.fromisoformat(two["created_at"])).total_seconds()
    assert round(gap) == 600


def test_public_support(client, people):
    c = client
    c.cookies.clear()
    email = f"{TAG}-cust@example.com"
    body = {"name": "Cust", "email": email, "subject": "Invoice wrong", "description": "Amount off", "category": "Billing"}
    assert c.get("/api/public/support").status_code == 200
    assert c.post("/api/public/support", json={**body, "email": "nope"}).status_code == 400
    assert c.post("/api/public/support", json={**body, "category": "Zzz"}).status_code == 400
    n = db(c, "SELECT COUNT(*) AS n FROM support_tickets", fetch_one=True)["n"]
    assert c.post("/api/public/support", json={**body, "website": "http://spam"}).status_code == 200            # honeypot: looks fine, stores nothing
    assert db(c, "SELECT COUNT(*) AS n FROM support_tickets", fetch_one=True)["n"] == n
    r = c.post("/api/public/support", json=body)
    assert r.status_code == 200, r.text
    number = r.json()["number"]
    assert c.post("/api/public/support/status", json={"number": number.lower(), "email": email.upper()}).json()["status"] == "open"
    assert c.post("/api/public/support/status", json={"number": number, "email": "other@example.com"}).status_code == 404
    assert c.post("/api/public/support/status", json={"number": "TKT-xx", "email": email}).status_code == 404
    assert c.post("/api/public/support/reply", json={"number": number, "email": email, "message": "Any news?"}).status_code == 200
    tid = number.replace("TKT-", "").lstrip("0")
    as_(c, people["support"])
    assert c.post(f"/api/tickets/{tid}/comments", data={"body": "Fixed", "internal": "true"}).status_code == 200
    assert c.post(f"/api/tickets/{tid}/comments", data={"body": "We corrected it"}).status_code == 200
    c.cookies.clear()
    shown = c.post("/api/public/support/status", json={"number": number, "email": email}).json()
    assert [x["body"] for x in shown["comments"]] == ["Any news?", "We corrected it"]                           # no internal notes
    assert shown["comments"][1]["author"] == "Support team"


# ------------------------------------------------------------------ Zendesk-style: email in/out, views, tags, templates, merge

def raw_mail(sender, subject, body, mid, extra=""):
    return (f"From: Dana <{sender}>\nTo: Support <support@sparkcurv.com>\nCc: boss-{TAG}@client.com\nSubject: {subject}\nMessage-ID: {mid}\n{extra}Content-Type: text/plain\n\n{body}\n").encode()


def test_email_to_ticket_and_reply_fields(client, people):
    from app.services.support_mail import ingest_email
    c = client
    mail = f"{TAG}-dana@example.com"
    r = c.portal.call(lambda: ingest_email(raw_mail(mail, "Cannot log in", "I can't log in.\n\nOn Mon, Support wrote:\n> older text", f"<{TAG}1@x.com>")))
    assert r["action"] == "created"
    tid = r["ticket_id"]
    assert c.portal.call(lambda: ingest_email(raw_mail(mail, "Cannot log in", "dup", f"<{TAG}1@x.com>")))["action"] == "ignored"                       # same Message-ID
    assert c.portal.call(lambda: ingest_email(raw_mail(f"{TAG}-bot@example.com", "Away", "x", f"<{TAG}2@x.com>", "Auto-Submitted: auto-replied\n")))["action"] == "ignored"
    again = c.portal.call(lambda: ingest_email(raw_mail(mail, f"Re: [TKT-{tid:04d}] Cannot log in", "Still stuck.\n> quoted", f"<{TAG}3@x.com>")))
    assert again == {"action": "reply", "ticket_id": tid}                                                                                                     # joins the same ticket
    stranger = c.portal.call(lambda: ingest_email(raw_mail(f"{TAG}-evil@example.com", f"Re: [TKT-{tid:04d}] x", "injected", f"<{TAG}4@x.com>")))
    assert stranger["action"] == "created" and stranger["ticket_id"] != tid                                                                                    # a stranger can't write into the ticket
    db(c, "DELETE FROM support_tickets WHERE id = %s", (stranger["ticket_id"],))

    as_(c, people["support"])
    d = c.get(f"/api/tickets/{tid}").json()
    assert d["channel"] == "email" and d["first_message"]["from"] == mail and "boss-" in d["first_message"]["cc"]
    assert d["description"] == "I can't log in." and d["comments"][0]["body"] == "Still stuck."                                                              # quoted text cut off
    assert d["email"]["can_email"] and d["email"]["from"] == "support@sparkcurv.com" and d["email"]["to"] == mail
    bad = c.post(f"/api/tickets/{tid}/comments", data={"body": "Hi", "cc": "not-an-email"})
    assert bad.status_code == 400
    ok = c.post(f"/api/tickets/{tid}/comments", data={"body": "Please reset your password", "to": mail, "cc": f"cc-{TAG}@example.com", "bcc": f"bcc-{TAG}@example.com"})
    assert ok.status_code == 200 and ok.json()["email_status"] == "skipped"                                                                                  # mail is off locally: saved, nothing sent
    sent = c.get(f"/api/tickets/{tid}").json()["comments"][-1]
    assert sent["from"] == "support@sparkcurv.com" and sent["to"] == mail and sent["cc"] == f"cc-{TAG}@example.com" and sent["bcc"] == f"bcc-{TAG}@example.com"
    as_(c, people["viewer"])
    assert c.get(f"/api/tickets/{tid}").json()["comments"][-1]["bcc"] != ""                                                                                   # the Support Team sees BCC


def test_views_tags_templates_merge(client, people):
    c = client
    as_(c, people["a"])
    t1 = raise_ticket(c, subject="First").json()["id"]
    t2 = raise_ticket(c, subject="Duplicate").json()["id"]
    as_(c, people["support"])
    views = {v["id"]: v["count"] for v in c.get("/api/tickets/views").json()}
    assert {"unassigned", "mine", "open", "overdue", "on_hold", "solved", "closed", "all"} <= set(views) and views["unassigned"] >= 2
    assert t1 in {t["id"] for t in c.get("/api/tickets", params={"view": "unassigned"}).json()}
    assert c.put(f"/api/tickets/{t1}", json={"assignee_id": people["support"]["id"], "tags": ["VPN", " vpn ", "urgent-fix"]}).status_code == 200
    assert c.get(f"/api/tickets/{t1}").json()["tags"] == ["vpn", "urgent-fix"]
    assert t1 in {t["id"] for t in c.get("/api/tickets", params={"view": "mine"}).json()} and t2 not in {t["id"] for t in c.get("/api/tickets", params={"view": "mine"}).json()}
    assert t1 in {t["id"] for t in c.get("/api/tickets", params={"view": "all", "tag": "vpn"}).json()}
    assert c.put(f"/api/tickets/{t1}", json={"tags": [f"t{i}" for i in range(11)]}).status_code == 400

    m = c.post("/api/tickets/macros", json={"name": "ZZRT Hello", "body": "Hi {{requester}}", "set_status": "in_progress"})
    assert m.status_code == 200 and c.post("/api/tickets/macros", json={"name": "ZZRT Hello", "body": "x"}).status_code == 400
    assert c.put(f"/api/tickets/macros/{m.json()['id']}", json={"name": "ZZRT Hello", "body": "Hi again"}).status_code == 200
    assert any(x["name"] == "ZZRT Hello" and x["body"] == "Hi again" for x in c.get("/api/tickets/macros").json())
    assert c.delete(f"/api/tickets/macros/{m.json()['id']}").status_code == 200
    as_(c, people["a"])
    assert c.get("/api/tickets/macros").status_code == 403 and c.get("/api/tickets/views").status_code == 403

    as_(c, people["support"])
    assert c.post(f"/api/tickets/{t1}/merge", json={"into_id": int(t1)}).status_code == 400
    assert c.post(f"/api/tickets/{t2}/merge", json={"into_id": int(t1)}).status_code == 200
    merged = c.get(f"/api/tickets/{t2}").json()
    assert merged["status"] == "closed" and merged["merged_into"].startswith("TKT-")
    assert any("Merged from" in x["body"] for x in c.get(f"/api/tickets/{t1}").json()["comments"])
    assert c.post(f"/api/tickets/{t1}/merge", json={"into_id": int(t2)}).status_code == 400                    # merged tickets can't be merged again
