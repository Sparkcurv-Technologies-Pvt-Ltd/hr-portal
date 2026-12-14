"""Application configuration: environment variables and constants.

``load_dotenv()`` runs at import time, before any ``os.environ`` read below.
"""

import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


load_dotenv()

# Office timezone, used where a local wall-clock time matters (e.g. on-time clock-in)
APP_TIMEZONE = ZoneInfo(os.environ.get("APP_TIMEZONE", "Asia/Kolkata"))

# Cookie security - detect HTTPS from FRONTEND_URL
IS_HTTPS = os.environ.get("FRONTEND_URL", "").startswith("https")
COOKIE_SECURE = IS_HTTPS
COOKIE_SAMESITE = "none" if IS_HTTPS else "lax"

# ── Gmail SMTP Email Utility ────────────────────────────────────────────────────
# SMTP_EMAIL / SMTP_PASSWORD take precedence; GMAIL_* names kept for older .env files
GMAIL_USER = os.environ.get("SMTP_EMAIL") or os.environ.get("GMAIL_USER", "")
GMAIL_APP_PASSWORD = os.environ.get("SMTP_PASSWORD") or os.environ.get("GMAIL_APP_PASSWORD", "")
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")
BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8001")
# Extra fixed emails to always notify (comma-separated in .env)
_extra_emails_raw = os.environ.get("EXTRA_NOTIFICATION_EMAILS", "")
EXTRA_NOTIFICATION_EMAILS = [e.strip() for e in _extra_emails_raw.split(",") if e.strip()]
# Notified on every new leave / permission request (comma-separated override in .env)
_request_emails_raw = os.environ.get(
    "REQUEST_NOTIFY_EMAILS",
    "ponish.jino@sparkcurv.com,Jebin.s@sparkcurv.com,ranjith.m@sparkcurv.com,senthil@sparkcurv.com,arun@sparkcurv.com",
)
REQUEST_NOTIFY_EMAILS = [e.strip() for e in _request_emails_raw.split(",") if e.strip()]
# Client Management: default GST % on invoices, the daily month-end invoice drafting job, and the public base URL used in proposal emails
CLIENT_MGMT_DEFAULT_TAX_PCT = float(os.environ.get("CLIENT_MGMT_DEFAULT_TAX_PCT", "18"))
CLIENT_MGMT_MONTH_END_ENABLED = os.environ.get("CLIENT_MGMT_MONTH_END_ENABLED", "true").strip().lower() not in ("0", "false", "no", "off")
PUBLIC_API_URL = os.environ.get("PUBLIC_API_URL", "").rstrip("/")   # e.g. https://hr.example.com ; empty = derived from the request
CLIENT_MGMT_FILE_MAX_BYTES = 10 * 1024 * 1024
# Letterhead on client documents (proposal, scope, agreement, invoice); override per deployment with environment variables
COMPANY_LEGAL_NAME = os.environ.get("COMPANY_LEGAL_NAME", "Sparkcurv Technologies Pvt Limited")
COMPANY_WEBSITE = os.environ.get("COMPANY_WEBSITE", "www.sparkcurv.com")
COMPANY_ADDRESS = os.environ.get("COMPANY_ADDRESS", "64/3 Thompson Street, Palace Road, Nagercoil, Tamil Nadu 629001")
COMPANY_TAGLINE = os.environ.get("COMPANY_TAGLINE", "DevOps • Cloud • Web & App Development • Cybersecurity")
COMPANY_SALES_EMAIL = os.environ.get("COMPANY_SALES_EMAIL", "sales@sparkcurv.com")
COMPANY_PHONE = os.environ.get("COMPANY_PHONE", "+91 96774 95028")
COMPANY_GSTIN = os.environ.get("COMPANY_GSTIN", "")                # printed on invoices when set
COMPANY_BANK_DETAILS = os.environ.get("COMPANY_BANK_DETAILS", "")   # e.g. "Bank: …\nA/c no: …\nIFSC: …" printed on invoices when set
CLIENT_MGMT_REMINDERS_ENABLED = os.environ.get("CLIENT_MGMT_REMINDERS_ENABLED", "false").strip().lower() not in ("0", "false", "no", "off")
CM_REMINDER_TIME = os.environ.get("CM_REMINDER_TIME", "09:00")   # office time (APP_TIMEZONE)
# Birthday and work anniversary emails to the employee
WISHES_ENABLED = os.environ.get("WISHES_ENABLED", "true").strip().lower() not in ("0", "false", "no", "off")
WISHES_TIME = os.environ.get("WISHES_TIME", "09:00")   # office time (APP_TIMEZONE)

# Superadmins: the only people who can give someone the Admin role or take it away (comma-separated override in .env)
SUPERADMIN_EMAILS = {e.strip().lower() for e in os.environ.get("SUPERADMIN_EMAILS", "ponish.jino@sparkcurv.com,arun@sparkcurv.com,jebin@sparkcurv.com,jebin.s@sparkcurv.com").split(",") if e.strip()}

ROOT_DIR = Path(__file__).parent.parent.parent  # backend/ (the directory server.py lives in)

MIME_TYPES = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
    "gif": "image/gif", "webp": "image/webp"
}

# JWT Config
JWT_ALGORITHM = "HS256"

# Constants
# Login → Logout must span 8 hours (pause time is not counted)
REQUIRED_WORK_HOURS = 8
TOTAL_WORK_HOURS = 8
MONTHLY_PERMISSION_HOURS = 2
MAX_PERMISSION_PER_USE = 2          # hours: the whole monthly allowance may be taken at once
ANNUAL_EARNED_LEAVE = 12            # credited on joining and each work anniversary
MAX_EARNED_LEAVE = 45               # EL above this on 31 December is paid in cash
EL_ENCASH_FROM_YEAR = 2026
ANNUAL_SICK_LEAVE = 12
SHORT_DAYS_FOR_HALF_LEAVE = 3
WORKING_DAYS_PER_MONTH = 22

# Holiday List
# Initial holiday list, copied into the `holidays` table on first start; admins manage holidays in the app after that
DEFAULT_HOLIDAYS = [
    {"date": "2026-01-01", "day": "Thursday", "festival": "New Year"},
    {"date": "2026-01-26", "day": "Monday", "festival": "Republic Day"},
    {"date": "2026-04-03", "day": "Friday", "festival": "Good Friday"},
    {"date": "2026-04-14", "day": "Tuesday", "festival": "Vishu"},
    {"date": "2026-05-01", "day": "Friday", "festival": "May Day"},
    {"date": "2026-05-27", "day": "Wednesday", "festival": "Bakrid (Tentative)"},
    {"date": "2026-08-15", "day": "Saturday", "festival": "Independence Day"},
    {"date": "2026-08-25", "day": "Tuesday", "festival": "Onam"},
    {"date": "2026-10-02", "day": "Friday", "festival": "Gandhi Jayanti"},
    {"date": "2026-10-20", "day": "Tuesday", "festival": "Vijayadasami"},
    {"date": "2026-11-08", "day": "Sunday", "festival": "Diwali"},
    {"date": "2026-12-25", "day": "Friday", "festival": "Christmas"},
]

SHIFTS = {}  # Legacy - no longer used. Shifts are stored as "HH:MM-HH:MM" in users.shift column

# Late coming counts from this date (YYYY-MM-DD), so days before the rule are never penalised
LATE_RULE_FROM = os.environ.get("LATE_RULE_FROM", "2026-12-07")

DEFAULT_SHIFT_START = "09:30"
DEFAULT_SHIFT_END = "17:30"

# Geofencing defaults (can be overridden in DB settings table)
DEFAULT_OFFICE_LAT = 8.1815   # Sparkcurv HQ, Nagercoil, Tamil Nadu
DEFAULT_OFFICE_LNG = 77.4294
DEFAULT_OFFICE_RADIUS_KM = 0.5  # 500 meters

DEFAULT_SALARY_COMPONENTS = [
    {"name": "Basic", "percentage": 50.0, "is_remainder": 0, "sort_order": 1},
    {"name": "House Rent Allowance", "percentage": 20.0, "is_remainder": 0, "sort_order": 2},
    {"name": "Medical Allowance", "percentage": 4.5, "is_remainder": 0, "sort_order": 3},
    {"name": "Conveyance Allowance", "percentage": 6.0, "is_remainder": 0, "sort_order": 4},
    {"name": "Special Allowance", "percentage": 0.0, "is_remainder": 1, "sort_order": 5},
]

# Bulk Payroll Processing
MONTH_NAMES = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]

CR_TYPES = ["Installation", "Maintenance", "Software", "Hardware", "Access", "Policy Change", "Salary Revision", "Leave Adjustment", "Shift Change", "General", "Other"]

# ── Income & Expense (Finance) — Admin only ─────────────────────────────────
FINANCE_DEFAULT_CATEGORIES = [
    ("Salary", "expense"), ("Rent", "expense"), ("Utilities", "expense"),
    ("Office Supplies", "expense"), ("Travel", "expense"), ("Marketing", "expense"),
    ("Software/Subscriptions", "expense"), ("Misc Expense", "expense"),
    ("Sales", "income"), ("Service Revenue", "income"), ("Investment", "income"), ("Misc Income", "income"),
]

# CORS - Allow frontend URL
frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:3000")
allowed_origins = [frontend_url]
# Also allow without trailing slash
if frontend_url.endswith("/"):
    allowed_origins.append(frontend_url.rstrip("/"))
else:
    allowed_origins.append(frontend_url + "/")


# Support tickets: every ticket gets a first reply within SLA_RESPONSE_MINUTES; the solve target depends on priority (hours).
# Counted on the clock; time On hold doesn't count.
SLA_RESPONSE_MINUTES = int(os.environ.get("SLA_RESPONSE_MINUTES", "10"))
SLA_RESOLVE_HOURS = {"urgent": 4, "high": 8, "medium": 24, "low": 72}

# Support mailbox: emails sent to SUPPORT_EMAIL become tickets; replies from the Support Team go out from it when mail is on.
# SUPPORT_MAIL_USER / SUPPORT_MAIL_PASSWORD is the mailbox login (IMAP to read, SMTP to send). Nothing is read or sent while they are empty.
SUPPORT_EMAIL = os.environ.get("SUPPORT_EMAIL", "support@sparkcurv.com").strip().lower()
SUPPORT_MAIL_USER = os.environ.get("SUPPORT_MAIL_USER", "")
SUPPORT_MAIL_PASSWORD = os.environ.get("SUPPORT_MAIL_PASSWORD", "")
SUPPORT_IMAP_HOST = os.environ.get("SUPPORT_IMAP_HOST", "imap.gmail.com")
SUPPORT_SMTP_HOST = os.environ.get("SUPPORT_SMTP_HOST", "smtp.gmail.com")
SUPPORT_MAIL_POLL_SECONDS = int(os.environ.get("SUPPORT_MAIL_POLL_SECONDS", "120"))
SUPPORT_INBOUND_SECRET = os.environ.get("SUPPORT_INBOUND_SECRET", "")   # set to accept mail forwarded to /api/public/support/inbound
