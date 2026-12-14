"""Support tickets (``/api/tickets``). Everyone can raise and follow their own tickets; the Support Team
(people given the "support" module in Role Access, and superadmins) sees all tickets, assigns, replies and closes."""

import json
import os
from datetime import timedelta
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.config import SLA_RESOLVE_HOURS, SLA_RESPONSE_MINUTES, SUPPORT_EMAIL
from app.core.permissions import module_flags, superadmin_ids
from app.core.security import get_current_user
from app.db import execute_query
from app.services import support_mail, tickets_core as tc


tickets_router = APIRouter(prefix="/tickets")


async def _flags(user: dict) -> dict:
    f = await module_flags(user, "support")
    return {"view": f["view"] or f["edit"] or f["delete"], "edit": f["edit"] or f["delete"]}


async def _ticket(ticket_id: int) -> dict:
    t = await execute_query("SELECT * FROM support_tickets WHERE id = %s", (ticket_id,), fetch_one=True)
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return t


async def _requester_email(t: dict) -> str:
    """Where a reply is emailed: the customer's address, or the work email of the employee who raised the ticket."""
    if t["customer_email"]:
        return t["customer_email"].lower()
    if t["requester_user_id"]:
        u = await execute_query("SELECT email FROM users WHERE id = %s", (t["requester_user_id"],), fetch_one=True)
        return (u["email"] if u else "").lower()
    return ""


def _mine(user: dict, t: dict) -> bool:
    return t["requester_user_id"] == int(user["id"])


@tickets_router.get("/meta")
async def meta(request: Request):
    user = await get_current_user(request)
    flags = await _flags(user)
    assignees = []
    if flags["view"]:
        sa = await superadmin_ids()
        rows = await execute_query(
            "SELECT DISTINCT u.id, u.name FROM users u LEFT JOIN user_permissions p ON p.user_id = u.id AND p.module = 'support' AND (p.can_view = 1 OR p.can_edit = 1 OR p.can_delete = 1) "
            "WHERE p.user_id IS NOT NULL" + (" OR u.id IN (" + ",".join(["%s"] * len(sa)) + ")" if sa else "") + " ORDER BY u.name", tuple(sa), fetch_all=True)
        assignees = [{"id": str(r["id"]), "name": r["name"]} for r in rows or []]
    return {"categories": tc.CATEGORIES, "priorities": tc.PRIORITIES, "statuses": tc.STATUSES, "sla": {"response_minutes": SLA_RESPONSE_MINUTES, "resolve_hours": SLA_RESOLVE_HOURS},
            "can_view_all": flags["view"], "can_manage": flags["edit"], "assignees": assignees, "me": str(user["id"]),
            "support_email": SUPPORT_EMAIL, "mail_on": support_mail.mailbox_ready()}


@tickets_router.post("")
async def raise_ticket(request: Request, subject: str = Form(...), description: str = Form(...), category: str = Form("Other"), priority: str = Form("medium"),
                       files: List[UploadFile] = File(default=[])):
    user = await get_current_user(request)
    subject = tc.clean_text(subject, 200, "Subject")
    description = tc.clean_text(description, 5000, "Description")
    prepared = await tc.prepare_files(files)
    tid = await tc.create_ticket(subject=subject, description=description, category=tc.check_category(category), priority=tc.check_priority(priority),
                                 requester_type="employee", requester_user_id=int(user["id"]))
    await tc.store_files(prepared, tid, None, int(user["id"]))
    return {"id": str(tid), "number": tc.number(tid), "message": f"Ticket {tc.number(tid)} raised"}


@tickets_router.get("")
async def list_tickets(request: Request, scope: str = "mine", status: str = "", priority: str = "", assignee: str = "", q: str = "", overdue: bool = False, view: str = "", tag: str = ""):
    user = await get_current_user(request)
    flags = await _flags(user)
    if view in VIEWS and flags["view"]:
        scope, status, assignee, overdue = "all", VIEWS[view]["status"], VIEWS[view]["assignee"], VIEWS[view]["overdue"]
    where, args = [], []
    if scope == "all" and flags["view"]:
        pass
    else:
        where.append("requester_user_id = %s"); args.append(int(user["id"]))
    if status == "active":
        where.append("status IN ('open','in_progress','on_hold')")
    elif status in tc.STATUSES:
        where.append("status = %s"); args.append(status)
    if priority in tc.PRIORITIES:
        where.append("priority = %s"); args.append(priority)
    if assignee == "unassigned":
        where.append("assignee_id IS NULL")
    elif assignee == "me":
        where.append("assignee_id = %s"); args.append(int(user["id"]))
    elif assignee.isdigit():
        where.append("assignee_id = %s"); args.append(int(assignee))
    if tag.strip():
        where.append("tags LIKE %s"); args.append(f'%"{tag.strip().lower()[:30]}"%')
    if q.strip():
        like = f"%{q.strip()[:100]}%"
        where.append("(subject LIKE %s OR description LIKE %s OR customer_name LIKE %s OR customer_email LIKE %s OR tags LIKE %s OR CONCAT('TKT-', LPAD(id,4,'0')) LIKE %s)")
        args += [like] * 6
    sql = "SELECT * FROM support_tickets" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY FIELD(status,'open','in_progress','on_hold','resolved','closed'), FIELD(priority,'urgent','high','medium','low'), created_at DESC LIMIT 300"
    rows = await execute_query(sql, tuple(args), fetch_all=True) or []
    names = await tc.names_for(rows)
    out = [tc.shape(r, names) for r in rows]
    if view == "mine" and flags["view"]:
        out = [t for t in out if t["assignee_id"] == str(user["id"])]
    if overdue:
        out = [t for t in out if "overdue" in t["sla"].values() and t["status"] in tc.OPEN_STATUSES]
    return out


@tickets_router.get("/stats")
async def stats(request: Request):
    user = await get_current_user(request)
    if not (await _flags(user))["view"]:
        raise HTTPException(status_code=403, detail="Only the Support Team can see this")
    rows = await execute_query("SELECT * FROM support_tickets WHERE status IN ('open','in_progress','on_hold')", fetch_all=True) or []
    by = {s: 0 for s in tc.STATUSES}
    for r in await execute_query("SELECT status, COUNT(*) AS n FROM support_tickets GROUP BY status", fetch_all=True) or []:
        by[r["status"]] = r["n"]
    return {"by_status": by, "unassigned": sum(1 for r in rows if not r["assignee_id"]),
            "overdue": sum(1 for r in rows if "overdue" in tc.sla_state(r).values()),
            "mine": sum(1 for r in rows if r["assignee_id"] == int(user["id"]))}


VIEWS = {   # Zendesk-style saved views for the Support Team
    "unassigned": {"label": "Unassigned", "status": "active", "assignee": "unassigned", "overdue": False},
    "mine": {"label": "My open tickets", "status": "active", "assignee": "me", "overdue": False},
    "open": {"label": "All open", "status": "active", "assignee": "", "overdue": False},
    "overdue": {"label": "Overdue", "status": "active", "assignee": "", "overdue": True},
    "on_hold": {"label": "On hold", "status": "on_hold", "assignee": "", "overdue": False},
    "solved": {"label": "Solved", "status": "resolved", "assignee": "", "overdue": False},
    "closed": {"label": "Closed", "status": "closed", "assignee": "", "overdue": False},
    "all": {"label": "All tickets", "status": "", "assignee": "", "overdue": False},
}


@tickets_router.get("/views")
async def views(request: Request):
    """The saved views with how many tickets are in each."""
    user = await get_current_user(request)
    if not (await _flags(user))["view"]:
        raise HTTPException(status_code=403, detail="Only the Support Team can see this")
    rows = await execute_query("SELECT * FROM support_tickets", fetch_all=True) or []
    me = int(user["id"])
    def active(r): return r["status"] in tc.OPEN_STATUSES
    counts = {
        "unassigned": sum(1 for r in rows if active(r) and not r["assignee_id"]),
        "mine": sum(1 for r in rows if active(r) and r["assignee_id"] == me),
        "open": sum(1 for r in rows if active(r)),
        "overdue": sum(1 for r in rows if active(r) and "overdue" in tc.sla_state(r).values()),
        "on_hold": sum(1 for r in rows if r["status"] == "on_hold"),
        "solved": sum(1 for r in rows if r["status"] == "resolved"),
        "closed": sum(1 for r in rows if r["status"] == "closed"),
        "all": len(rows),
    }
    return [{"id": k, "label": v["label"], "count": counts[k]} for k, v in VIEWS.items()]


class MacroBody(BaseModel):
    name: str
    body: str
    set_status: str = ""


def _macro(r: dict) -> dict:
    return {"id": str(r["id"]), "name": r["name"], "body": r["body"] or "", "set_status": r["set_status"] or ""}


async def _require_support(request: Request, edit: bool) -> dict:
    user = await get_current_user(request)
    flags = await _flags(user)
    if not (flags["edit"] if edit else flags["view"]):
        raise HTTPException(status_code=403, detail="Only the Support Team can do this")
    return user


def _clean_macro(m: MacroBody) -> tuple:
    if m.set_status and m.set_status not in tc.STATUSES:
        raise HTTPException(status_code=400, detail="Unknown status")
    return tc.clean_text(m.name, 80, "Template name"), tc.clean_text(m.body, 5000, "Template text"), m.set_status


@tickets_router.get("/macros")
async def list_macros(request: Request):
    await _require_support(request, edit=False)
    return [_macro(r) for r in await execute_query("SELECT * FROM support_macros ORDER BY name", fetch_all=True) or []]


@tickets_router.post("/macros")
async def add_macro(body: MacroBody, request: Request):
    await _require_support(request, edit=True)
    name, text, st = _clean_macro(body)
    if await execute_query("SELECT id FROM support_macros WHERE name = %s", (name,), fetch_one=True):
        raise HTTPException(status_code=400, detail="A template with this name already exists")
    mid = await execute_query("INSERT INTO support_macros (name, body, set_status, created_at) VALUES (%s,%s,%s,%s)", (name, text, st, tc.iso(tc.now())), last_id=True)
    return _macro(await execute_query("SELECT * FROM support_macros WHERE id = %s", (mid,), fetch_one=True))


@tickets_router.put("/macros/{macro_id}")
async def edit_macro(macro_id: int, body: MacroBody, request: Request):
    await _require_support(request, edit=True)
    name, text, st = _clean_macro(body)
    if await execute_query("SELECT id FROM support_macros WHERE name = %s AND id <> %s", (name, macro_id), fetch_one=True):
        raise HTTPException(status_code=400, detail="A template with this name already exists")
    await execute_query("UPDATE support_macros SET name=%s, body=%s, set_status=%s WHERE id=%s", (name, text, st, macro_id))
    return {"message": "Saved"}


@tickets_router.delete("/macros/{macro_id}")
async def delete_macro(macro_id: int, request: Request):
    await _require_support(request, edit=True)
    await execute_query("DELETE FROM support_macros WHERE id = %s", (macro_id,))
    return {"message": "Deleted"}


@tickets_router.get("/attachments/{att_id}")
async def download(att_id: int, request: Request):
    user = await get_current_user(request)
    a = await execute_query("SELECT * FROM support_ticket_attachments WHERE id = %s", (att_id,), fetch_one=True)
    if not a:
        raise HTTPException(status_code=404, detail="File not found")
    t = await _ticket(a["ticket_id"])
    flags = await _flags(user)
    internal = False
    if a["comment_id"]:
        c = await execute_query("SELECT is_internal FROM support_ticket_comments WHERE id = %s", (a["comment_id"],), fetch_one=True)
        internal = bool(c and c["is_internal"])
    if not (flags["view"] or (_mine(user, t) and not internal)):
        raise HTTPException(status_code=403, detail="You can't open this file")
    path = tc.UPLOAD_DIR / a["stored_name"]
    if not path.exists():
        raise HTTPException(status_code=404, detail="File is missing")
    return FileResponse(path, filename=a["filename"], headers={"X-Content-Type-Options": "nosniff"})


@tickets_router.get("/{ticket_id}")
async def get_ticket(ticket_id: int, request: Request):
    user = await get_current_user(request)
    t = await _ticket(ticket_id)
    flags = await _flags(user)
    if not (flags["view"] or _mine(user, t)):
        raise HTTPException(status_code=403, detail="You can't open this ticket")
    comments = await execute_query("SELECT * FROM support_ticket_comments WHERE ticket_id = %s ORDER BY id", (ticket_id,), fetch_all=True) or []
    if not flags["view"]:
        comments = [c for c in comments if not c["is_internal"]]
    atts = await execute_query("SELECT id, comment_id, filename, size FROM support_ticket_attachments WHERE ticket_id = %s ORDER BY id", (ticket_id,), fetch_all=True) or []
    visible = {c["id"] for c in comments}
    names = await tc.names_for([t])
    shaped = tc.shape(t, names)
    shaped["comments"] = [{"id": str(c["id"]), "author": c["author_name"], "from_support": bool(c["from_support"]), "internal": bool(c["is_internal"]), "body": c["body"], "created_at": c["created_at"],
                           "channel": c["channel"] or "web", "from": c["from_addr"] or "", "to": c["to_addr"] or "", "cc": c["cc_addr"] or "",
                           "bcc": (c["bcc_addr"] or "") if flags["view"] else "", "email_status": c["email_status"] or "",
                           "files": [{"id": str(a["id"]), "name": a["filename"], "size": a["size"]} for a in atts if a["comment_id"] == c["id"]]} for c in comments]
    shaped["files"] = [{"id": str(a["id"]), "name": a["filename"], "size": a["size"]} for a in atts if a["comment_id"] is None]
    shaped["first_message"] = {"channel": shaped["channel"], "from": (t["customer_email"] or "") if shaped["channel"] == "email" else "", "to": t.get("to_addr") or "", "cc": t.get("cc_addr") or ""}
    shaped["customer_email"] = shaped["customer_email"] if flags["view"] else ""
    reply_to = await _requester_email(t) if flags["view"] else ""
    shaped["email"] = {"can_email": bool(reply_to), "from": SUPPORT_EMAIL, "to": reply_to, "mail_on": support_mail.mailbox_ready()}
    shaped["can_manage"] = flags["edit"]
    shaped["can_reply"] = (flags["edit"] or _mine(user, t)) and t["status"] != "closed"
    return shaped


class TicketUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    category: Optional[str] = None
    assignee_id: Optional[int] = None
    unassign: bool = False
    tags: Optional[list[str]] = None


@tickets_router.put("/{ticket_id}")
async def update_ticket(ticket_id: int, body: TicketUpdate, request: Request):
    user = await get_current_user(request)
    if not (await _flags(user))["edit"]:
        raise HTTPException(status_code=403, detail="Only the Support Team can change tickets")
    t = await _ticket(ticket_id)
    sets, args = [], []
    t_now = tc.now()
    resp_due, res_due = tc.parse(t["response_due"]), tc.parse(t["resolve_due"])
    due_changed = False
    if body.priority and body.priority != t["priority"]:
        tc.check_priority(body.priority)
        created = tc.parse(t["created_at"])
        old_res = created + timedelta(hours=SLA_RESOLVE_HOURS[t["priority"]])
        new_res = created + timedelta(hours=SLA_RESOLVE_HOURS[body.priority])
        res_due = new_res + (res_due - old_res)         # the first-reply target stays 10 minutes for every priority; keep time already spent On hold
        sets.append("priority = %s"); args.append(body.priority)
        due_changed = True
    if body.category and body.category != t["category"]:
        sets.append("category = %s"); args.append(tc.check_category(body.category))
    if body.tags is not None:
        clean = []
        for tag in body.tags:
            tag = " ".join(tag.lower().split())[:30].replace('"', "")
            if tag and tag not in clean:
                clean.append(tag)
        if len(clean) > 10:
            raise HTTPException(status_code=400, detail="At most 10 tags")
        sets.append("tags = %s"); args.append(json.dumps(clean))
    if body.unassign:
        sets.append("assignee_id = NULL")
    elif body.assignee_id is not None:
        if body.assignee_id not in {int(a["id"]) for a in (await meta(request))["assignees"]}:
            raise HTTPException(status_code=400, detail="That person is not in the Support Team")
        sets.append("assignee_id = %s"); args.append(body.assignee_id)
    if body.status and body.status != t["status"]:
        if body.status not in tc.STATUSES:
            raise HTTPException(status_code=400, detail="Unknown status")
        sets.append("status = %s"); args.append(body.status)
        if body.status == "on_hold":
            sets.append("hold_started_at = %s"); args.append(tc.iso(t_now))
        elif t["status"] == "on_hold" and t["hold_started_at"]:      # time on hold doesn't count: push the targets back
            held = t_now - tc.parse(t["hold_started_at"])
            sets.append("hold_started_at = NULL")
            resp_due, res_due, due_changed = resp_due + held, res_due + held, True
        if body.status in ("resolved", "closed") and not t["resolved_at"]:
            sets.append("resolved_at = %s"); args.append(tc.iso(t_now))
        elif body.status in ("open", "in_progress", "on_hold"):
            sets.append("resolved_at = NULL")
    if due_changed:
        sets += ["response_due = %s", "resolve_due = %s"]; args += [tc.iso(resp_due), tc.iso(res_due)]
    if not sets:
        return {"message": "Nothing to change"}
    sets.append("updated_at = %s"); args.append(tc.iso(t_now))
    await execute_query(f"UPDATE support_tickets SET {', '.join(sets)} WHERE id = %s", tuple(args + [ticket_id]))
    return {"message": "Ticket updated"}


@tickets_router.post("/{ticket_id}/comments")
async def comment(ticket_id: int, request: Request, body: str = Form(...), internal: bool = Form(False), to: str = Form(""), cc: str = Form(""), bcc: str = Form(""),
                  files: List[UploadFile] = File(default=[])):
    user = await get_current_user(request)
    t = await _ticket(ticket_id)
    flags = await _flags(user)
    support = flags["edit"]
    if not (support or _mine(user, t)):
        raise HTTPException(status_code=403, detail="You can't reply to this ticket")
    if t["status"] == "closed":
        raise HTTPException(status_code=400, detail="This ticket is closed. Please raise a new ticket.")
    text = tc.clean_text(body, 5000, "Reply")
    prepared = await tc.prepare_files(files)
    is_internal = bool(internal and support)
    from_support = support      # a reply from a Support Team member counts as the support reply, even on a ticket they raised themselves
    reply_to = await _requester_email(t)
    can_email = bool(reply_to)
    to_l = cc_l = bcc_l = []
    mid, status = None, ""
    if from_support and can_email and not is_internal:
        for label, raw in (("To", to), ("CC", cc), ("BCC", bcc)):
            for part in [p for p in raw.replace(";", ",").split(",") if p.strip()]:
                if not support_mail.addresses(part):
                    raise HTTPException(status_code=400, detail=f"{label}: \"{part.strip()}\" is not a valid email address")
        to_l = support_mail.addresses(to) or [reply_to]
        cc_l, bcc_l = support_mail.addresses(cc), support_mail.addresses(bcc)
        if len(to_l) + len(cc_l) + len(bcc_l) > 15:
            raise HTTPException(status_code=400, detail="Too many email addresses (up to 15)")
        mid = support_mail.new_message_id()
        last = await execute_query("SELECT message_id FROM support_ticket_comments WHERE ticket_id = %s AND message_id IS NOT NULL ORDER BY id DESC LIMIT 1", (ticket_id,), fetch_one=True)
        parent = (last["message_id"] if last else None) or t.get("message_id") or ""
        status = await support_mail.send_reply(t, body=text, to=to_l, cc=cc_l, bcc=bcc_l, message_id=mid, in_reply_to=parent, references=parent, files=prepared)
    cid = await tc.add_comment(t, body=text, author_user_id=int(user["id"]), author_name=user["name"], is_internal=is_internal, from_support=from_support,
                               from_addr=SUPPORT_EMAIL if to_l else "", to_addr=", ".join(to_l), cc_addr=", ".join(cc_l), bcc_addr=", ".join(bcc_l),
                               message_id=mid, channel="email" if to_l else "web", email_status=status)
    await tc.store_files(prepared, ticket_id, cid, int(user["id"]))
    msg = "Reply added"
    if status == "skipped":
        msg = "Reply saved. It was not emailed because email sending is off."
    elif status == "failed":
        msg = "Reply saved, but the email could not be sent."
    return {"message": msg, "email_status": status}


class MergeBody(BaseModel):
    into_id: int


@tickets_router.post("/{ticket_id}/merge")
async def merge(ticket_id: int, body: MergeBody, request: Request):
    """Fold a duplicate ticket into another: its messages move over and it is closed."""
    user = await _require_support(request, edit=True)
    src = await _ticket(ticket_id)
    dst = await _ticket(body.into_id)
    if src["id"] == dst["id"]:
        raise HTTPException(status_code=400, detail="Pick a different ticket to merge into")
    if dst["merged_into"] or src["merged_into"]:
        raise HTTPException(status_code=400, detail="A merged ticket can't be merged again")
    if dst["status"] == "closed":
        raise HTTPException(status_code=400, detail="Pick a ticket that is not closed")
    t_now = tc.iso(tc.now())
    await tc.add_comment(dst, body=f"Merged from {tc.number(src['id'])}: {src['subject']}\n\n{src['description']}", author_user_id=int(user["id"]), author_name=user["name"],
                         is_internal=True, from_support=True)
    await execute_query("UPDATE support_ticket_comments SET ticket_id = %s WHERE ticket_id = %s", (dst["id"], src["id"]))
    await execute_query("UPDATE support_ticket_attachments SET ticket_id = %s WHERE ticket_id = %s", (dst["id"], src["id"]))
    await execute_query("UPDATE support_tickets SET status = 'closed', merged_into = %s, resolved_at = COALESCE(resolved_at, %s), updated_at = %s WHERE id = %s", (dst["id"], t_now, t_now, src["id"]))
    await tc.add_comment(src, body=f"Merged into {tc.number(dst['id'])}.", author_user_id=int(user["id"]), author_name=user["name"], is_internal=True, from_support=True)
    return {"message": f"{tc.number(src['id'])} merged into {tc.number(dst['id'])}"}
