"""Public support page for customers (``/api/public/support``): raise a ticket, check its status and reply. No login.
A customer proves a ticket is theirs with its number plus the email they used. Guards: honeypot field, length limits, per-address rate limit."""

import time
from collections import defaultdict, deque

import hmac

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.core.config import SUPPORT_INBOUND_SECRET
from app.db import execute_query
from app.services import support_mail, tickets_core as tc
from app.services.cm_core import valid_email


public_support_router = APIRouter(prefix="/public/support")

RATE_LIMIT, RATE_WINDOW = 8, 600   # requests per address per 10 minutes
_hits: dict = defaultdict(deque)

PAGE = """<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Support</title>
<style>body{font-family:Arial,sans-serif;background:#eef2fb;margin:0;padding:20px;color:#0f172a}.c{max-width:560px;margin:0 auto 18px;background:#fff;border-radius:14px;padding:24px}
h1{color:#0020f8;margin:0 0 4px;font-size:22px}h2{margin:0 0 10px;font-size:17px}p.s{color:#475569;font-size:14px;margin:0 0 12px}label{display:block;margin:10px 0;font-size:13px;font-weight:600}
input,textarea,select{display:block;width:100%;box-sizing:border-box;padding:10px;margin-top:4px;border:1px solid #cbd5e1;border-radius:8px;font:inherit;font-weight:400;background:#fff}
button{width:100%;padding:12px;border:0;border-radius:10px;background:#0020f8;color:#fff;font-weight:700;font-size:15px;cursor:pointer;margin-top:6px}button:disabled{opacity:.6}
.hp{position:absolute;left:-5000px;height:0;overflow:hidden}.m{margin-top:10px;font-size:14px}.ok{color:#047857}.err{color:#b91c1c}
.cm{border:1px solid #e2e8f0;border-radius:10px;padding:10px;margin:8px 0;font-size:14px;white-space:pre-wrap}.cm b{display:block;font-size:12px;color:#64748b;margin-bottom:4px}</style></head>
<body><div class=c><h1>Support</h1><p class=s>Tell us what is wrong and our support team will get back to you.</p>
<form id=n novalidate><label>Your name *<input name=name maxlength=200 autocomplete=name></label><label>Email *<input name=email type=email maxlength=255 autocomplete=email></label>
<label>Category<select name=category></select></label><label>Subject *<input name=subject maxlength=200></label>
<label>What happened? *<textarea name=description rows=5 maxlength=5000></textarea></label>
<div class=hp aria-hidden=true><label>Website<input name=website tabindex=-1 autocomplete=off></label></div>
<button type=submit>Send ticket</button><p class=m id=m1 role=status></p></form></div>
<div class=c><h2>Check a ticket</h2><form id=s novalidate><label>Ticket number<input name=number placeholder="TKT-0001" maxlength=20></label>
<label>Email you used<input name=email type=email maxlength=255></label><button type=submit>Check status</button><p class=m id=m2 role=status></p></form>
<div id=t></div></div>
<script>
var CATS=%CATS%;var sel=document.querySelector('#n select');CATS.forEach(function(c){var o=document.createElement('option');o.textContent=c;sel.appendChild(o)});
function post(path,body){return fetch(location.pathname+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).then(function(r){return r.json().then(function(j){return{ok:r.ok,j:j}})})}
function val(f){var o={};Array.prototype.forEach.call(f.elements,function(e){if(e.name)o[e.name]=e.value});return o}
function esc(s){return String(s).replace(/[&<>]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;'}[c]})}
function say(el,ok,t){el.className='m '+(ok?'ok':'err');el.textContent=t}
document.getElementById('n').addEventListener('submit',function(ev){ev.preventDefault();var f=ev.target,m=document.getElementById('m1'),b=f.querySelector('button');b.disabled=true;
post('',val(f)).then(function(r){b.disabled=false;if(r.ok){say(m,true,r.j.message);f.reset()}else say(m,false,typeof r.j.detail==='string'?r.j.detail:'Please check the form.')}).catch(function(){b.disabled=false;say(m,false,'Could not send. Please try again.')})});
var cur=null;
function show(j){var h='<p><b>'+esc(j.number)+'</b> · '+esc(j.status)+'</p><p>'+esc(j.subject)+'</p>';j.comments.forEach(function(c){h+='<div class=cm><b>'+esc(c.author)+' · '+esc(c.created_at.slice(0,16).replace('T',' '))+'</b>'+esc(c.body)+'</div>'});
if(j.status!=='closed')h+='<form id=r><label>Add a reply<textarea name=message rows=3 maxlength=5000></textarea></label><button type=submit>Send reply</button><p class=m id=m3></p></form>';document.getElementById('t').innerHTML=h;
var rf=document.getElementById('r');if(rf)rf.addEventListener('submit',function(e){e.preventDefault();post('/reply',{number:cur.number,email:cur.email,message:rf.message.value}).then(function(r){if(r.ok)lookup();else say(document.getElementById('m3'),false,typeof r.j.detail==='string'?r.j.detail:'Could not send.')})})}
function lookup(){var m=document.getElementById('m2');post('/status',cur).then(function(r){if(r.ok){m.textContent='';show(r.j)}else{document.getElementById('t').innerHTML='';say(m,false,typeof r.j.detail==='string'?r.j.detail:'Not found.')}})}
document.getElementById('s').addEventListener('submit',function(ev){ev.preventDefault();cur=val(ev.target);lookup()});
</script></body></html>"""


def _limited(who: str) -> bool:
    now = time.monotonic()
    q = _hits[who]
    while q and now - q[0] > RATE_WINDOW:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        return True
    q.append(now)
    if len(_hits) > 5000:
        for k in [k for k, v in _hits.items() if not v or now - v[-1] > RATE_WINDOW]:
            _hits.pop(k, None)
    return False


def _who(request: Request) -> str:
    return request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "unknown")


@public_support_router.get("", response_class=HTMLResponse)
async def page():
    import json
    return HTMLResponse(PAGE.replace("%CATS%", json.dumps(tc.CATEGORIES)), headers={"X-Content-Type-Options": "nosniff"})


class NewTicket(BaseModel):
    name: str = ""
    email: str = ""
    category: str = "Other"
    subject: str = ""
    description: str = ""
    website: str = ""   # honeypot


@public_support_router.post("")
async def raise_ticket(data: NewTicket, request: Request):
    if data.website.strip():
        return {"message": "Thank you. We have received your ticket."}      # a bot: look successful, store nothing
    if _limited(_who(request)):
        raise HTTPException(status_code=429, detail="Too many requests from your connection. Please try again in a few minutes.")
    name = tc.clean_text(data.name, 200, "Your name")
    email = tc.clean_text(data.email, 255, "Email").lower()
    if not valid_email(email):
        raise HTTPException(status_code=400, detail="That email address doesn't look right")
    tid = await tc.create_ticket(subject=tc.clean_text(data.subject, 200, "Subject"), description=tc.clean_text(data.description, 5000, "Description"),
                                 category=tc.check_category(data.category), priority="medium", requester_type="customer", customer_name=name, customer_email=email)
    return {"number": tc.number(tid), "message": f"Thank you. Your ticket number is {tc.number(tid)}. Keep it, with your email, to check progress."}


async def _find(number: str, email: str) -> dict:
    number, email = (number or "").strip().upper(), (email or "").strip().lower()
    digits = number.replace("TKT-", "")
    t = await execute_query("SELECT * FROM support_tickets WHERE id = %s AND requester_type = 'customer' AND LOWER(customer_email) = %s", (int(digits), email), fetch_one=True) if digits.isdigit() and email else None
    if not t:
        raise HTTPException(status_code=404, detail="We couldn't find that ticket. Check the number and email.")
    return t


class Lookup(BaseModel):
    number: str = ""
    email: str = ""


@public_support_router.post("/status")
async def status(data: Lookup, request: Request):
    if _limited(_who(request)):
        raise HTTPException(status_code=429, detail="Too many requests from your connection. Please try again in a few minutes.")
    t = await _find(data.number, data.email)
    rows = await execute_query("SELECT author_name, body, created_at, from_support FROM support_ticket_comments WHERE ticket_id = %s AND is_internal = 0 ORDER BY id", (t["id"],), fetch_all=True) or []
    return {"number": tc.number(t["id"]), "subject": t["subject"], "status": t["status"].replace("_", " "),
            "comments": [{"author": "Support team" if c["from_support"] else (c["author_name"] or "You"), "body": c["body"], "created_at": c["created_at"]} for c in rows]}


class Reply(Lookup):
    message: str = ""


@public_support_router.post("/reply")
async def reply(data: Reply, request: Request):
    if _limited(_who(request)):
        raise HTTPException(status_code=429, detail="Too many requests from your connection. Please try again in a few minutes.")
    t = await _find(data.number, data.email)
    if t["status"] == "closed":
        raise HTTPException(status_code=400, detail="This ticket is closed. Please raise a new one.")
    await tc.add_comment(t, body=tc.clean_text(data.message, 5000, "Reply"), author_name=t["customer_name"] or "Customer", from_support=False)
    return {"message": "Reply added"}


@public_support_router.post("/inbound")
async def inbound_email(request: Request):
    """A mail provider forwards each email to the support address here (raw message as the body). Needs SUPPORT_INBOUND_SECRET in the X-Inbound-Secret header."""
    if not SUPPORT_INBOUND_SECRET:
        raise HTTPException(status_code=404, detail="Not found")
    if not hmac.compare_digest(request.headers.get("x-inbound-secret", ""), SUPPORT_INBOUND_SECRET):
        raise HTTPException(status_code=403, detail="Not allowed")
    raw = await request.body()
    if not raw or len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Message is empty or too large")
    return await support_mail.ingest_email(raw)
