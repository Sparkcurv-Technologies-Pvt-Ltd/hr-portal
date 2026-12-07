"""Offer letter, relieving letter and experience certificate PDFs (ReportLab)."""

import io
import os
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.core.config import COMPANY_ADDRESS, COMPANY_LEGAL_NAME, COMPANY_PHONE, COMPANY_SALES_EMAIL, COMPANY_WEBSITE, ROOT_DIR


NAVY = colors.HexColor("#0B1E5B")
BRAND = colors.HexColor("#0020F8")
INK = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#64748B")
PAGE_W, PAGE_H = A4
MARGIN_X = 56

LETTER_TYPES = {
    "offer": "Offer Letter",
    "relieving": "Relieving Letter",
    "experience": "Experience Certificate",
}


def pretty_date(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d %B %Y")
    except (TypeError, ValueError):
        return value or ""


def _chrome(canvas, doc) -> None:
    canvas.saveState()
    logo = os.path.join(ROOT_DIR, "uploads", "sparkcurv-logo-full.png")
    drawn = False
    if os.path.exists(logo):
        try:
            img = ImageReader(logo)
            iw, ih = img.getSize()
            w = 140
            h = w * ih / iw
            canvas.drawImage(img, MARGIN_X, PAGE_H - 40 - h, width=w, height=h, mask="auto")
            drawn = True
        except Exception:
            pass
    if not drawn:
        canvas.setFillColor(NAVY)
        canvas.setFont("Helvetica-Bold", 18)
        canvas.drawString(MARGIN_X, PAGE_H - 62, "SPARKCURV")
    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica-Bold", 10)
    canvas.drawRightString(PAGE_W - MARGIN_X, PAGE_H - 52, COMPANY_LEGAL_NAME.upper())
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(PAGE_W - MARGIN_X, PAGE_H - 65, COMPANY_ADDRESS)
    canvas.setStrokeColor(BRAND)
    canvas.setLineWidth(1.5)
    canvas.line(MARGIN_X, PAGE_H - 90, PAGE_W - MARGIN_X, PAGE_H - 90)
    canvas.setStrokeColor(colors.HexColor("#E2E8F0"))
    canvas.setLineWidth(0.75)
    canvas.line(MARGIN_X, 56, PAGE_W - MARGIN_X, 56)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawCentredString(PAGE_W / 2, 42, " | ".join(x for x in (COMPANY_WEBSITE, COMPANY_SALES_EMAIL, COMPANY_PHONE) if x))
    canvas.restoreState()


def _esc(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def generate_letter_pdf(kind: str, d: dict) -> io.BytesIO:
    """``d``: name, designation, department, employee_code, letter_date, joining_date, last_working_date, ctc, reporting_to, signatory_name, signatory_title (all dates YYYY-MM-DD)."""
    title = LETTER_TYPES[kind]
    body = ParagraphStyle("B", fontName="Helvetica", fontSize=10.5, leading=17, textColor=INK, spaceAfter=10)
    head = ParagraphStyle("H", parent=body, fontName="Helvetica-Bold", fontSize=14, textColor=NAVY, alignment=1, spaceAfter=18)
    right = ParagraphStyle("R", parent=body, alignment=2)
    name, desig, dept = _esc(d["name"]), _esc(d["designation"]), _esc(d.get("department"))
    company = _esc(COMPANY_LEGAL_NAME)
    in_dept = f" in the {dept} department" if dept else ""
    code = f" (Employee ID: {_esc(d['employee_code'])})" if d.get("employee_code") else ""
    join, last = pretty_date(d.get("joining_date")), pretty_date(d.get("last_working_date"))

    parts = [Paragraph(f"Date: {pretty_date(d['letter_date'])}", right), Spacer(1, 6), Paragraph(title.upper(), head)]
    if kind == "offer":
        ctc = f"Your annual cost to company (CTC) will be <b>INR {_esc(d['ctc'])}</b>, with the break-up as per company policy. " if d.get("ctc") else ""
        report = f"You will report to {_esc(d['reporting_to'])}. " if d.get("reporting_to") else ""
        parts += [
            Paragraph(f"Dear <b>{name}</b>,", body),
            Paragraph(f"We are pleased to offer you the position of <b>{desig}</b>{in_dept} at {company}. Your date of joining will be <b>{join}</b>.", body),
            Paragraph(f"{ctc}{report}Your employment will be governed by the company's policies on working hours, leave, conduct and confidentiality, as updated from time to time.", body),
            Paragraph("You will be on probation for 3 months from your date of joining, and your confirmation will be communicated in writing. The notice period is 30 days during probation and 2 months after confirmation. It applies to both you and the Company. The Company may pay salary in lieu of notice, and may accept payment in lieu from you at its discretion.", body),
            Paragraph("This offer is subject to satisfactory verification of your documents and references. Please sign and return a copy of this letter as your acceptance.", body),
            Paragraph("We look forward to welcoming you to the team.", body),
        ]
    elif kind == "relieving":
        parts += [
            Paragraph(f"To whom it may concern,", body),
            Paragraph(f"This is to certify that <b>{name}</b>{code} was employed with {company} as <b>{desig}</b>{in_dept} from <b>{join}</b> to <b>{last}</b>.", body),
            Paragraph(f"Their resignation has been accepted and they are relieved from their duties with effect from the close of working hours on <b>{last}</b>. All dues and company assets have been settled as per our records.", body),
            Paragraph("We thank them for their contribution and wish them success in the future.", body),
        ]
    else:
        parts += [
            Paragraph("To whom it may concern,", body),
            Paragraph(f"This is to certify that <b>{name}</b>{code} worked with {company} as <b>{desig}</b>{in_dept} from <b>{join}</b> to <b>{last}</b>.", body),
            Paragraph("During this period their conduct and performance were found to be satisfactory. We wish them all the best in their future endeavours.", body),
        ]
    parts += [Spacer(1, 28), Paragraph("Yours sincerely,", body), Spacer(1, 30)]
    if d.get("signatory_name"):
        parts.append(Paragraph(f"<b>{_esc(d['signatory_name'])}</b>", body))
    if d.get("signatory_title"):
        parts.append(Paragraph(_esc(d["signatory_title"]), body))
    parts.append(Paragraph(f"For {company}", body))
    if kind == "offer":
        parts += [Spacer(1, 24), Paragraph("Accepted by: ______________________ &nbsp;&nbsp;&nbsp; Date: ______________", body)]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=115, bottomMargin=80, leftMargin=MARGIN_X, rightMargin=MARGIN_X, title=title, author="Sparkcurv HR Portal")
    doc.build(parts, onFirstPage=_chrome, onLaterPages=_chrome)
    buf.seek(0)
    return buf
