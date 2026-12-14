"""Support mailbox: emails sent to the support address become tickets (or replies on a ticket), and Support Team replies go out by email.

Reading: ``ingest_email`` turns one raw email into a ticket or a reply. It is fed by a mailbox poller (IMAP, when SUPPORT_MAIL_USER/PASSWORD are set)
or by the secured ``/api/public/support/inbound`` address that a mail provider can forward to.
Sending: ``send_reply`` emails a public reply when mail is on. With no mailbox login the reply is only saved ("not sent")."""

import asyncio
import imaplib
import logging
import re
import smtplib
import ssl
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import getaddresses, make_msgid, parseaddr

from app.core.config import (GMAIL_APP_PASSWORD, GMAIL_USER, SUPPORT_EMAIL, SUPPORT_IMAP_HOST, SUPPORT_MAIL_PASSWORD, SUPPORT_MAIL_POLL_SECONDS,
                             SUPPORT_MAIL_USER, SUPPORT_SMTP_HOST)
from app.db import execute_query
from app.services import tickets_core as tc
from app.services.cm_core import valid_email

logger = logging.getLogger("hr_portal")

TOKEN = re.compile(r"TKT-(\d{1,6})", re.I)
QUOTE_START = re.compile(r"^(on .+ wrote:|-{2,}\s*original message\s*-{2,}|from:\s.+|_{5,}|>.*)$", re.I)
MAX_BODY = 5000


def mailbox_ready() -> bool:
    return bool(SUPPORT_MAIL_USER and SUPPORT_MAIL_PASSWORD)


def _smtp_login() -> tuple:
    """(user, password) used to send: the support mailbox, else the portal's normal mail account."""
    if SUPPORT_MAIL_USER and SUPPORT_MAIL_PASSWORD:
        return SUPPORT_MAIL_USER, SUPPORT_MAIL_PASSWORD
    return GMAIL_USER, GMAIL_APP_PASSWORD


def addresses(value: str) -> list:
    """Valid, lower-cased, de-duplicated addresses from a comma separated string."""
    out = []
    for _, addr in getaddresses([value or ""]):
        addr = addr.strip().lower()
        if addr and valid_email(addr) and addr not in out:
            out.append(addr)
    return out


def _clean_body(msg) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    text = part.get_content() if part else ""
    if part is not None and part.get_content_type() == "text/html":
        text = re.sub(r"(?is)<(script|style).*?</\1>", "", text)
        text = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", text)
        text = re.sub(r"<[^>]+>", "", text)
    lines = []
    for line in text.replace("\r", "").split("\n"):
        if QUOTE_START.match(line.strip()) and lines:        # the quoted earlier message starts here: cut it off
            break
        lines.append(line)
    return "\n".join(lines).strip()[:MAX_BODY]


def _attachments(msg) -> list:
    out = []
    for part in msg.iter_attachments():
        name = part.get_filename() or ""
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        data = part.get_payload(decode=True) or b""
        if name and ext in tc.ALLOWED_EXT and 0 < len(data) <= tc.MAX_FILE and len(out) < tc.MAX_FILES:
            out.append((re.sub(r"[^\w.\- ]", "_", name)[:150], ext, data))
    return out


async def _known_sender(ticket: dict, sender: str) -> bool:
    """A reply may join a ticket only when it comes from someone already on it."""
    if sender == (ticket["customer_email"] or "").lower():
        return True
    if sender in addresses(f"{ticket.get('to_addr') or ''},{ticket.get('cc_addr') or ''}"):
        return True
    rows = await execute_query("SELECT from_addr, to_addr, cc_addr FROM support_ticket_comments WHERE ticket_id = %s", (ticket["id"],), fetch_all=True) or []
    return any(sender in addresses(f"{r['from_addr']},{r['to_addr']},{r['cc_addr']}") for r in rows)


async def _find_ticket(subject: str, refs: list) -> dict | None:
    for ref in refs:
        row = await execute_query("SELECT ticket_id FROM support_ticket_comments WHERE message_id = %s", (ref,), fetch_one=True)
        if row:
            return await execute_query("SELECT * FROM support_tickets WHERE id = %s", (row["ticket_id"],), fetch_one=True)
        row = await execute_query("SELECT * FROM support_tickets WHERE message_id = %s", (ref,), fetch_one=True)
        if row:
            return row
    m = TOKEN.search(subject or "")
    return await execute_query("SELECT * FROM support_tickets WHERE id = %s", (int(m.group(1)),), fetch_one=True) if m else None


async def ingest_email(raw: bytes) -> dict:
    """Turn one raw email into a new ticket or a reply. Returns ``{"action": "created" | "reply" | "ignored", "ticket_id": ...}``."""
    msg = message_from_bytes(raw, policy=policy.default)
    name, sender = parseaddr(str(msg.get("From", "")))
    sender = sender.strip().lower()
    message_id = str(msg.get("Message-ID", "")).strip()[:255]
    auto = str(msg.get("Auto-Submitted", "no")).lower() != "no" or str(msg.get("Precedence", "")).lower() in ("bulk", "junk", "list") or "x-autoreply" in msg or "x-autorespond" in msg
    if not sender or not valid_email(sender) or sender == SUPPORT_EMAIL or sender == (SUPPORT_MAIL_USER or "").lower() or auto:
        return {"action": "ignored", "reason": "automatic or own mail"}
    if message_id and (await execute_query("SELECT id FROM support_ticket_comments WHERE message_id = %s", (message_id,), fetch_one=True)
                       or await execute_query("SELECT id FROM support_tickets WHERE message_id = %s", (message_id,), fetch_one=True)):
        return {"action": "ignored", "reason": "already received"}
    subject = " ".join(str(msg.get("Subject", "")).split())[:200] or "(no subject)"
    body = _clean_body(msg) or "(empty message)"
    to_addr, cc_addr = ", ".join(addresses(str(msg.get("To", "")))), ", ".join(addresses(str(msg.get("Cc", ""))))
    refs = [r for r in re.findall(r"<[^>]+>", f"{msg.get('In-Reply-To', '')} {msg.get('References', '')}")][::-1]
    files = _attachments(msg)

    ticket = await _find_ticket(subject, refs)
    if ticket and await _known_sender(ticket, sender):
        cid = await tc.add_comment(ticket, body=body, author_name=name or sender, from_support=False, from_addr=sender, to_addr=to_addr, cc_addr=cc_addr, message_id=message_id, channel="email")
        await tc.store_files(files, ticket["id"], cid, None)
        return {"action": "reply", "ticket_id": ticket["id"]}
    subject = re.sub(r"\[?\s*TKT-\d{1,6}\s*\]?", "", subject, flags=re.I)
    subject = re.sub(r"^\s*((re|fw|fwd)\s*:\s*)+", "", subject, flags=re.I).strip(" -:") or "(no subject)"
    tid = await tc.create_ticket(subject=subject, description=body, category="General question", priority="medium", requester_type="customer",
                                 customer_name=(name or sender)[:200], customer_email=sender, channel="email", message_id=message_id, to_addr=to_addr, cc_addr=cc_addr)
    await tc.store_files(files, tid, None, None)
    return {"action": "created", "ticket_id": tid}


# ------------------------------------------------------------------ reading the mailbox

def _fetch_unseen() -> list:
    """Raw emails not read yet from the support mailbox; each is marked read once fetched."""
    out = []
    box = imaplib.IMAP4_SSL(SUPPORT_IMAP_HOST, timeout=30)
    try:
        box.login(SUPPORT_MAIL_USER, SUPPORT_MAIL_PASSWORD)
        box.select("INBOX")
        _, data = box.search(None, "UNSEEN")
        for num in (data[0].split() if data and data[0] else [])[:50]:
            _, parts = box.fetch(num, "(RFC822)")
            if parts and parts[0]:
                out.append(parts[0][1])
        return out
    finally:
        try:
            box.logout()
        except Exception:
            pass


async def poll_once() -> int:
    handled = 0
    for raw in await asyncio.to_thread(_fetch_unseen):
        try:
            if (await ingest_email(raw))["action"] != "ignored":
                handled += 1
        except Exception as e:
            logger.warning(f"Support mail: could not handle an email: {e}")
    return handled


async def _loop() -> None:
    while True:
        try:
            n = await poll_once()
            if n:
                logger.info(f"Support mail: {n} email(s) added to tickets")
        except Exception as e:
            logger.warning(f"Support mailbox check failed: {e}")
        await asyncio.sleep(max(30, SUPPORT_MAIL_POLL_SECONDS))


def start_support_mail() -> None:
    if mailbox_ready():
        asyncio.create_task(_loop())
        logger.info(f"Support mailbox {SUPPORT_EMAIL} is read every {SUPPORT_MAIL_POLL_SECONDS}s")
    else:
        logger.info("Support mailbox login not set: emails are not read and replies are not emailed")


# ------------------------------------------------------------------ sending

def _send(msg: EmailMessage, recipients: list) -> None:
    user, password = _smtp_login()
    with smtplib.SMTP_SSL(SUPPORT_SMTP_HOST, 465, context=ssl.create_default_context(), timeout=30) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg, to_addrs=recipients)


async def send_reply(ticket: dict, *, body: str, to: list, cc: list, bcc: list, message_id: str, in_reply_to: str, references: str, files: list) -> str:
    """Email a public reply. Returns 'sent', 'skipped' (no mail login: nothing is sent) or 'failed'."""
    user, password = _smtp_login()
    if not (user and password) or not to:
        return "skipped"
    msg = EmailMessage()
    msg["Subject"] = f"Re: [{tc.number(ticket['id'])}] {ticket['subject']}"
    msg["From"] = f"Sparkcurv Support <{SUPPORT_EMAIL}>"
    msg["Reply-To"] = SUPPORT_EMAIL
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg["Message-ID"] = message_id
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = references or in_reply_to
    msg.set_content(f"{body}\n\n--\nSparkcurv Support\nTicket {tc.number(ticket['id'])}")
    for name, ext, data in files:
        msg.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
    try:
        await asyncio.to_thread(_send, msg, to + cc + bcc)           # BCC people get it but are not named in the headers
        return "sent"
    except Exception as e:
        logger.warning(f"Support reply email failed for {tc.number(ticket['id'])}: {e}")
        return "failed"


def new_message_id() -> str:
    return make_msgid(domain=SUPPORT_EMAIL.split("@")[-1])
