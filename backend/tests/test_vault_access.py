"""The Vault is opened by Role Access (permission matrix, module "vault"): no grant, no Vault."""
import os
import uuid

os.environ["REMINDERS_ENABLED"] = "false"
os.environ["CLIENT_MGMT_REMINDERS_ENABLED"] = "false"

import pytest
from fastapi.testclient import TestClient

import app.core.email as email_core  # noqa: E402
from app.core import permissions
from app.core.security import hash_password
from app.db import execute_query
from server import app

TAG, PASSWORD = "zzvault", "Pw12345!"


@pytest.fixture(scope="module")
def client():
    email_core._send_email = lambda *a, **k: None
    with TestClient(app) as c:
        yield c
        ids = [r["id"] for r in run(c, f"SELECT id FROM users WHERE email LIKE '{TAG}-%%@example.com'", fetch_all=True) or []]
        for item in run(c, f"SELECT id FROM vault_items WHERE title LIKE '{TAG}%%'", fetch_all=True) or []:
            run(c, "DELETE FROM vault_shares WHERE item_id = %s", (item["id"],))
            run(c, "DELETE FROM vault_audit WHERE item_id = %s", (item["id"],))
            run(c, "DELETE FROM vault_items WHERE id = %s", (item["id"],))
        for uid in ids:
            for table in ("user_permissions", "vault_shares"):
                run(c, f"DELETE FROM {table} WHERE user_id = %s", (uid,))
            run(c, "DELETE FROM users WHERE id = %s", (uid,))


def run(c, sql, args=(), **kw):
    return c.portal.call(lambda: execute_query(sql, args, **kw))


def person(c, role="employee"):
    email = f"{TAG}-{uuid.uuid4().hex[:8]}@example.com"
    uid = run(c, "INSERT INTO users (email, password_hash, name, role, created_at) VALUES (%s, %s, %s, %s, %s)",
              (email, hash_password(PASSWORD), f"{TAG} {role}", role, "2026-01-01T00:00:00+00:00"), last_id=True)
    return uid, email


def login(c, email):
    c.cookies.clear()
    r = c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return c.get("/api/auth/me").json()


def granting_admin(c):
    """Grants only count when an admin made them."""
    found = c.portal.call(permissions.admin_ids)
    return found[0] if found else person(c, "admin")[0]


def grant(c, uid, **flags):
    admin = granting_admin(c)
    run(c, "DELETE FROM user_permissions WHERE user_id = %s AND module = 'vault'", (uid,))
    run(c, "INSERT INTO user_permissions (user_id, module, can_view, can_edit, can_delete, granted_by, updated_at) VALUES (%s, 'vault', 1, %s, %s, %s, %s)",
        (uid, int(flags.get("edit", False)), int(flags.get("delete", False)), admin, "2026-01-01"))


def test_vault_needs_a_matrix_grant(client):
    c = client
    uid, email = person(c)
    other, _ = person(c)
    me = login(c, email)
    assert me["vault_access"] is False and me["vault_editor"] is False
    assert c.get("/api/vault/items").status_code == 403
    # a share alone does not open the Vault
    item = run(c, "INSERT INTO vault_items (title, category, username, url, secret_enc, notes_enc, owner_id, created_by, updated_by, created_at, updated_at) VALUES (%s,'General','','','x','',NULL,'a','a','n','n')",
               (f"{TAG} shared",), last_id=True)
    run(c, "INSERT INTO vault_shares (item_id, user_id, can_edit, created_at) VALUES (%s, %s, 0, 'n')", (item, uid))
    assert c.get("/api/vault/items").status_code == 403 and c.post(f"/api/vault/items/{item}/reveal").status_code == 404

    grant(c, uid)                                   # View
    me = login(c, email)
    assert me["vault_access"] is True and me["vault_editor"] is False
    assert [i["id"] for i in c.get("/api/vault/items").json()] == [str(item)]
    assert c.post("/api/vault/items", json={"title": f"{TAG} no", "secret": "s"}).status_code == 403

    grant(c, uid, edit=True)                        # Create / Edit
    login(c, email)
    r = c.post("/api/vault/items", json={"title": f"{TAG} mine", "secret": "s3cret"})
    assert r.status_code == 200, r.text
    mine = r.json()["id"]
    assert c.post(f"/api/vault/items/{mine}/reveal").json()["secret"] == "s3cret"
    people = {p["id"]: p for p in c.get("/api/vault/people").json()}
    assert people[str(other)]["has_access"] is False
    assert c.delete(f"/api/vault/items/{mine}").status_code == 403      # no Delete yet
    assert c.delete(f"/api/vault/items/{item}").status_code == 403      # shared with them, not theirs

    grant(c, uid, edit=True, delete=True)
    login(c, email)
    assert {i["id"]: i["can_delete"] for i in c.get("/api/vault/items").json()} == {mine: True, str(item): False}
    assert c.delete(f"/api/vault/items/{mine}").status_code == 200

    run(c, "DELETE FROM user_permissions WHERE user_id = %s", (uid,))   # taking the grant away closes it again
    login(c, email)
    assert c.get("/api/vault/items").status_code == 403
