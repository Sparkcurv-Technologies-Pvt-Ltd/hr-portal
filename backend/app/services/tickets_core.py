"""Support tickets: shared rules (numbers, SLA targets, attachments, shaping rows for the API)."""

import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, UploadFile

from app.core.config import ROOT_DIR, SLA_RESOLVE_HOURS, SLA_RESPONSE_MINUTES
from app.db import execute_query


CATEGORIES = ["Technical issue", "Account / Access", "Billing", "HR / Payroll", "Facilities", "General question", "Other"]
PRIORITIES = ["low", "medium", "high", "urgent"]
STATUSES = ["open", "in_progress", "on_hold", "resolved", "closed"]
OPEN_STATUSES = ("open", "in_progress", "on_hold")
UPLOAD_DIR = ROOT_DIR / "uploads" / "tickets"
MAX_FILE = 5 * 1024 * 1024
MAX_FILES = 5
ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "webp", "pdf", "txt", "log", "csv", "doc", "docx", "xls", "xlsx", "zip"}


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat()


def parse(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def number(ticket_id: int) -> str:
    return f"TKT-{int(ticket_id):04d}"


def due_times(created: datetime, priority: str) -> tuple:
    return iso(created + timedelta(minutes=SLA_RESPONSE_MINUTES)), iso(created + timedelta(hours=SLA_RESOLVE_HOURS[priority]))


def clean_text(value: str, limit: int, label: str, required: bool = True) -> str:
    value = (value or "").strip()
    if required and not value:
        raise HTTPException(status_code=400, detail=f"{label} is required")
    if len(value) > limit:
        raise HTTPException(status_code=400, detail=f"{label} is too long (up to {limit} characters)")
    return value


def check_category(value: str) -> str:
    if value not in CATEGORIES:
        raise HTTPException(status_code=400, detail="Pick a category from the list")
    return value


def check_priority(value: str) -> str:
    if value not in PRIORITIES:
        raise HTTPException(status_code=400, detail="Priority must be Low, Medium, High or Urgent")
    return value


def sla_state(row: dict) -> dict:
    """Response and resolution targets: 'met', 'ok', 'overdue' or 'paused' (ticket On hold)."""
    t = now()
    out = {}
    for key, due_col, done_col in (("response", "response_due", "first_response_at"), ("resolve", "resolve_due", "resolved_at")):
        due, done = parse(row.get(due_col)), parse(row.get(done_col))
        if done:
            out[key] = "met" if done <= due else "overdue"
        elif row["status"] == "on_hold":
            out[key] = "paused"
        elif row["status"] == "closed":
            out[key] = "ok"
        else:
            out[key] = "overdue" if t > due else "ok"
    return out


def shape(row: dict, names: dict) -> dict:
    return {
        "id": str(row["id"]), "number": number(row["id"]), "subject": row["subject"], "description": row["description"],
        "category": row["category"], "priority": row["priority"], "status": row["status"],
        "requester_type": row["requester_type"],
        "requester_id": str(row["requester_user_id"]) if row["requester_user_id"] else None,
        "requester_name": names.get(row["requester_user_id"]) or row["customer_name"] or "",
        "customer_email": row["customer_email"] or "",
        "assignee_id": str(row["assignee_id"]) if row["assignee_id"] else None,
        "assignee_name": names.get(row["assignee_id"], ""),
        "channel": row.get("channel") or "web", "tags": json.loads(row.get("tags") or "[]"), "merged_into": number(row["merged_into"]) if row.get("merged_into") else None,
        "created_at": row["created_at"], "updated_at": row["updated_at"],
        "first_response_at": row["first_response_at"], "resolved_at": row["resolved_at"],
        "response_due": row["response_due"], "resolve_due": row["resolve_due"], "sla": sla_state(row),
    }


async def names_for(rows: list) -> dict:
    ids = {r["requester_user_id"] for r in rows if r.get("requester_user_id")} | {r["assignee_id"] for r in rows if r.get("assignee_id")}
    if not ids:
        return {}
    got = await execute_query("SELECT id, name FROM users WHERE id IN (" + ",".join(["%s"] * len(ids)) + ")", tuple(ids), fetch_all=True)
    return {r["id"]: r["name"] for r in got or []}


async def prepare_files(files: list) -> list:
    """Check uploaded files (count, type, size) before anything is saved; returns ``[(name, ext, bytes)]``."""
    files = [f for f in (files or []) if f and f.filename]
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=400, detail=f"At most {MAX_FILES} files at a time")
    out = []
    for f in files:
        ext = (f.filename.rsplit(".", 1)[-1] if "." in f.filename else "").lower()
        if ext not in ALLOWED_EXT:
            raise HTTPException(status_code=400, detail=f"{f.filename}: this file type isn't allowed")
        data = await f.read()
        if len(data) > MAX_FILE:
            raise HTTPException(status_code=400, detail=f"{f.filename}: files must be under 5MB")
        out.append((re.sub(r"[^\w.\- ]", "_", os.path.basename(f.filename))[:150], ext, data))
    return out


async def store_files(prepared: list, ticket_id: int, comment_id, user_id) -> None:
    """Write checked files to disk under random names and record them."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for name, ext, data in prepared:
        stored = f"{uuid.uuid4().hex}.{ext}"
        (UPLOAD_DIR / stored).write_bytes(data)
        await execute_query("INSERT INTO support_ticket_attachments (ticket_id, comment_id, filename, stored_name, size, uploaded_by, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                            (ticket_id, comment_id, name, stored, len(data), user_id, iso(now())))


async def create_ticket(*, subject, description, category, priority, requester_type, requester_user_id=None, customer_name="", customer_email="",
                        channel="web", message_id=None, to_addr="", cc_addr="") -> int:
    created = now()
    resp_due, res_due = due_times(created, priority)
    tid = await execute_query(
        """INSERT INTO support_tickets (subject, description, category, priority, status, requester_type, requester_user_id, customer_name, customer_email,
                                created_at, updated_at, response_due, resolve_due, channel, message_id, to_addr, cc_addr, tags) VALUES (%s,%s,%s,%s,'open',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'[]')""",
        (subject, description, category, priority, requester_type, requester_user_id, customer_name, customer_email, iso(created), iso(created), resp_due, res_due, channel, message_id, to_addr, cc_addr), last_id=True)
    return tid


async def add_comment(ticket: dict, *, body, author_user_id=None, author_name="", is_internal=False, from_support=False,
                      from_addr="", to_addr="", cc_addr="", bcc_addr="", message_id=None, channel="web", email_status="") -> int:
    t = now()
    cid = await execute_query(
        """INSERT INTO support_ticket_comments (ticket_id, author_user_id, author_name, is_internal, from_support, body, created_at,
                                                 from_addr, to_addr, cc_addr, bcc_addr, message_id, channel, email_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (ticket["id"], author_user_id, author_name, int(is_internal), int(from_support), body, iso(t), from_addr, to_addr, cc_addr, bcc_addr, message_id, channel, email_status), last_id=True)
    sets, args = ["updated_at = %s"], [iso(t)]
    if from_support and not is_internal and not ticket["first_response_at"]:
        sets.append("first_response_at = %s"); args.append(iso(t))
    if not from_support and ticket["status"] in ("resolved",):       # the requester replied after a fix: reopen
        sets.append("status = 'open'"); sets.append("resolved_at = NULL")
    await execute_query(f"UPDATE support_tickets SET {', '.join(sets)} WHERE id = %s", tuple(args + [ticket["id"]]))
    return cid
