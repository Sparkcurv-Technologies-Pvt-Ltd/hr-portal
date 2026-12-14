"""Offer letter, relieving letter and experience certificate PDFs (ReportLab)."""

import io
import os
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.config import COMPANY_ADDRESS, COMPANY_LEGAL_NAME, COMPANY_PHONE, COMPANY_SALES_EMAIL, COMPANY_WEBSITE, ROOT_DIR


NAVY = colors.HexColor("#0B1E5B")
BRAND = colors.HexColor("#0020F8")
INK = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#64748B")
PAGE_W, PAGE_H = A4
MARGIN_X = 56

LETTER_TYPES = {
    "relieving": "Relieving Letter",
    "experience": "Experience Certificate",
    "internship_offer": "Internship Letter",
    "internship_certificate": "Internship Certificate",
}


def pretty_date(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d %B %Y")
    except (TypeError, ValueError):
        return value or ""


LOGO = os.path.join(ROOT_DIR, "uploads", "sparkcurv-logo-full.png")


def _logo(canvas, cx, top, width):
    """Draw the company logo centred on ``cx`` with its top edge at ``top``; returns its height (0 if no logo file)."""
    if not os.path.exists(LOGO):
        return 0
    try:
        img = ImageReader(LOGO)
        iw, ih = img.getSize()
        h = width * ih / iw
        canvas.drawImage(img, cx - width / 2, top - h, width=width, height=h, mask="auto")
        return h
    except Exception:
        return 0


def _chrome(canvas, doc) -> None:
    """Letterhead: centred logo and a thin rule on every page, address footer."""
    canvas.saveState()
    h = _logo(canvas, PAGE_W / 2, PAGE_H - 34, 190)
    if not h:
        canvas.setFillColor(NAVY)
        canvas.setFont("Helvetica-Bold", 20)
        canvas.drawCentredString(PAGE_W / 2, PAGE_H - 70, "SPARKCURV")
    canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
    canvas.setLineWidth(0.75)
    canvas.line(MARGIN_X, PAGE_H - 112, PAGE_W - MARGIN_X, PAGE_H - 112)
    canvas.line(MARGIN_X, 56, PAGE_W - MARGIN_X, 56)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawCentredString(PAGE_W / 2, 42, COMPANY_LEGAL_NAME + ", " + COMPANY_ADDRESS)
    canvas.drawCentredString(PAGE_W / 2, 32, " | ".join(x for x in (COMPANY_PHONE, COMPANY_SALES_EMAIL, COMPANY_WEBSITE) if x))
    canvas.restoreState()


def _esc(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _money(text: str):
    """'2,10,000' -> 210000.0, or None when it is not a plain number."""
    try:
        return float(str(text).replace(",", "").replace("₹", "").replace("INR", "").strip())
    except ValueError:
        return None


def _inr(n: float) -> str:
    """Indian digit grouping: 210000 -> 2,10,000."""
    s = str(int(round(n)))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def _fit(text, font, size, max_w, min_size=14):
    while size > min_size and stringWidth(text, font, size) > max_w:
        size -= 1
    return size


def _spaced(canvas, text, x, y, font, size, space, color, anchor="c"):
    """Centred text with letter spacing."""
    canvas.saveState()
    canvas.setFillColor(color)
    t = canvas.beginText()
    t.setFont(font, size)
    t.setCharSpace(space)
    w = stringWidth(text, font, size) + space * len(text)
    t.setTextOrigin(x - w / 2 if anchor == "c" else x, y)
    t.textOut(text)
    canvas.drawText(t)
    canvas.restoreState()


def _certificate(d: dict) -> io.BytesIO:
    """Landscape internship certificate: blue side panels, centred wording, signatory and date lines."""
    W, H = landscape(A4)
    buf = io.BytesIO()
    c = __import__("reportlab.pdfgen.canvas", fromlist=["Canvas"]).Canvas(buf, pagesize=(W, H))
    c.setTitle("Internship Certificate")
    c.setAuthor("Sparkcurv HR Portal")
    blue = colors.HexColor("#2B2BEB")
    gold = colors.HexColor("#C9A227")
    for side in (0, 1):
        def X(v):
            return v if side == 0 else W - v
        path = c.beginPath()
        path.moveTo(X(0), 0)
        path.lineTo(X(80), 0)
        path.curveTo(X(95), H * 0.25, X(70), H * 0.40, X(90), H * 0.55)
        path.curveTo(X(105), H * 0.70, X(75), H * 0.85, X(88), H)
        path.lineTo(X(0), H)
        path.close()
        c.setFillColor(blue)
        c.setStrokeColor(gold)
        c.setLineWidth(1.5)
        c.drawPath(path, fill=1, stroke=0)
        line = c.beginPath()
        line.moveTo(X(80), 0)
        line.curveTo(X(95), H * 0.25, X(70), H * 0.40, X(90), H * 0.55)
        line.curveTo(X(105), H * 0.70, X(75), H * 0.85, X(88), H)
        c.drawPath(line, fill=0, stroke=1)
    cx = W / 2
    _logo(c, cx, H - 28, 230)
    _spaced(c, "CERTIFICATE", cx, H - 175, "Helvetica", 46, 9, NAVY)
    _spaced(c, "THIS IS TO CERTIFY THAT", cx, H - 215, "Helvetica", 10, 3.5, MUTED)
    name = d["name"].strip()
    size = _fit(name, "Helvetica", 24, W - 300)
    _spaced(c, name, cx, H - 248, "Helvetica", size, 4, NAVY)
    c.setFillColor(colors.HexColor("#4B5563"))
    c.setFont("Helvetica", 18)
    c.drawCentredString(cx, H - 282, "has successfully completed an Internship Program at")
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 15)
    c.drawCentredString(cx, H - 308, COMPANY_LEGAL_NAME)
    j, e = pretty_date(d.get("joining_date")), pretty_date(d.get("last_working_date"))
    c.setFont("Helvetica-Bold", 15)
    _spaced(c, f"{j}  -  {e}", cx, H - 336, "Helvetica-Bold", 15, 1.5, NAVY)
    role = "as " + d["designation"].strip()
    _spaced(c, role, cx, H - 362, "Helvetica-Bold", _fit(role, "Helvetica-Bold", 15, W - 300, 10), 1.5, NAVY)
    # signature and date lines
    c.setStrokeColor(colors.HexColor("#9CA3AF"))
    c.setLineWidth(1.2)
    c.line(150, 128, 300, 128)
    c.line(W - 300, 128, W - 150, 128)
    _spaced(c, "AUTHORIZED SIGNATORY", 225, 112, "Helvetica-Bold", 7.5, 1.8, MUTED)
    _spaced(c, "DATE", W - 225, 112, "Helvetica-Bold", 7.5, 1.8, MUTED)
    c.setFillColor(INK)
    c.setFont("Helvetica", 10)
    try:
        ld = datetime.strptime(d["letter_date"], "%Y-%m-%d").strftime("%d-%m-%Y")
    except ValueError:
        ld = d["letter_date"]
    c.drawCentredString(W - 225, 134, ld)
    if d.get("signatory_name"):
        c.setFont("Helvetica-Bold", 9)
        c.drawCentredString(225, 134, d["signatory_name"])
    # footer band
    c.setFillColor(blue)
    c.roundRect(110, 26, W - 220, 34, 16, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica", 8.5)
    c.drawCentredString(cx, 40, " | ".join(x for x in (COMPANY_ADDRESS, COMPANY_PHONE, COMPANY_SALES_EMAIL, COMPANY_WEBSITE) if x))
    c.showPage()
    c.save()
    buf.seek(0)
    return buf


def _annexure_pages(body, bold, company, d, name, kind):
    """Annexure A (salary structure, when a number was entered), B (terms) and C (documents) for the offer letters."""
    sub = ParagraphStyle("Sub", parent=bold, alignment=1, fontSize=11, spaceAfter=6)
    title = ParagraphStyle("An", parent=bold, alignment=1, fontSize=13, spaceAfter=4)
    out = []
    amount = _money(d.get("ctc"))
    intern = kind == "internship_offer"
    loc = _esc(d.get("work_location") or "Nagercoil")
    sign_both = lambda: [Spacer(1, 26), Table([["For " + COMPANY_LEGAL_NAME, ""], ["__________________________", f"__________________________"], ["Signature", f"Signature {name}"]],
                                              colWidths=[(PAGE_W - 2 * MARGIN_X) / 2] * 2, style=TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 9.5), ("FONT", (0, 0), (0, 0), "Helvetica-Bold", 9.5), ("TOPPADDING", (0, 0), (-1, -1), 6)]))]
    if amount and not intern:
        out += [PageBreak(), Paragraph("ANNEXURE - A", title), Paragraph("Salary Structure", sub), Spacer(1, 12)]
        parts = [("Basic Salary", 0.50), ("House Rent Allowance (HRA)", 0.25), ("Special Allowance", 0.20), ("Conveyance Allowance", 0.05)]
        rows = [["Particulars", "Per Annum"]] + [[n, "Rs. " + _inr(amount * f)] for n, f in parts]
        rows += [["Gross Salary (Fixed)", "Rs. " + _inr(amount)], ["Net In-Hand Salary", "Rs. " + _inr(amount)]]
        t = Table(rows, colWidths=[(PAGE_W - 2 * MARGIN_X) * 0.55, (PAGE_W - 2 * MARGIN_X) * 0.45])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B2BEB")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 11), ("FONT", (0, 1), (-1, -1), "Helvetica", 11),
                               ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                               ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
        out += [t] + sign_both()
    if not intern:
        terms = [
            ("1. Term of Employment :", "Your employment with " + company + " is intended to be for an indefinite period, subject to termination as per the terms of this Agreement and applicable Indian laws."),
            ("2. Exclusivity of Service :", "This is a full-time position, and you are expected to dedicate your full professional efforts exclusively to " + company + ". Any other employment or consultancy must be approved in writing by the Company. You agree not to use any third-party confidential information in your duties."),
            ("3. Office Work Expectations:", f"As an employee working from the {loc} office, you are expected to maintain a professional and secure work environment and office decorum at all times. {company} will provide access to company-specific software and applications as required."),
            ("4. Confidentiality and Data Security :", "You must handle all Company information with the highest level of confidentiality, following data protection guidelines. All data, documents, and devices related to your work must be securely managed and promptly returned upon termination of employment."),
            ("5. Termination:", "<i><b>- Voluntary Resignation :</b></i> You may resign from your role by providing <b>60 days' written notice</b>. Alternatively, you may opt for a payout in lieu of the notice period, subject to management approval.<br/><i><b>- Termination by the Company :</b></i> The Company may terminate your employment at any time with 30 days' notice or salary in lieu thereof. In cases of misconduct, termination may be immediate, without notice or severance. During the notice period, you must fulfill all duties and return Company property as per exit guidelines."),
            ("6. Holidays and Leave :", "Paid leaves and holidays will be provided per Company policy. Leave requests must be pre-approved, and any unauthorized absence will be treated as unpaid leave. Medical leaves more than 2 days must be supported by a medical certificate."),
            ("7. Performance and Conduct :", "You are expected to adhere to Company policies and maintain a high standard of professionalism and performance. Violation of Company policies may result in disciplinary action."),
            ("8. Non-Solicitation :", "For one year post-employment, you agree not to solicit or encourage any Company clients, employees, or vendors to terminate or reduce their relationship with " + company + "."),
            ("9. Assignment :", "This Agreement is personal and may not be transferred by you. " + company + " retains the right to assign this Agreement to affiliates, successors, or subsidiaries."),
            ("10. Governing Law and Dispute Resolution :", "This Agreement is governed by the laws of India. All disputes arising from this Agreement shall be resolved by arbitration per the Indian Arbitration and Conciliation Act, 1996, with the venue set in Tamilnadu."),
        ]
        out += [PageBreak(), Paragraph("ANNEXURE - B", title), Paragraph("TERMS AND CONDITIONS OF EMPLOYMENT", sub), Spacer(1, 10)]
        for h, t in terms:
            out.append(Paragraph(f"<b>{h}</b> {t}", body))
        out += [Paragraph("By signing below, you confirm that you have read, understood, and agree to abide by the above terms and conditions.", body), Spacer(1, 22),
                Paragraph("__________________________", body), Paragraph(f"Signature: {name}", body)]
    out += [PageBreak(), Paragraph("ANNEXURE - C" if not intern else "ANNEXURE - A", title), Paragraph("Document Submission Requirements:", sub), Spacer(1, 10),
            Paragraph("At the time of joining, please submit clear and valid copies of the following documents (if applicable):", body)]
    docs = ["Education Certificates (10th, 12th, Graduation, Post-Graduation, and any relevant certifications)" if not intern else "College ID card and latest mark sheet or bonafide certificate",
            "Updated Resume", "Four Passport-Size Color Photographs", "Proof of Age (birth certificate or any government-issued ID)",
            "Proof of Address (Aadhar card, utility bill, or other government-issued documents)", "Copy of PAN Card"]
    for i, t in enumerate(docs, 1):
        out.append(Paragraph(f"{i}. {t}", ParagraphStyle("L", parent=body, leftIndent=18, firstLineIndent=-12, spaceAfter=4)))
    out += [Spacer(1, 10), Paragraph("Please send all the scanned copies over official email address for verification.", body)]
    return out


def generate_letter_pdf(kind: str, d: dict) -> io.BytesIO:
    """``d``: name, designation, department, employee_code, letter_date, joining_date, last_working_date, ctc, reporting_to, address, work_location, signatory_name, signatory_title (all dates YYYY-MM-DD)."""
    title = LETTER_TYPES[kind]
    if kind == "internship_certificate":
        return _certificate(d)
    sans = ParagraphStyle("B", fontName="Helvetica", fontSize=10.5, leading=15.5, textColor=INK, spaceAfter=10, alignment=4)
    serif = ParagraphStyle("S", parent=sans, fontName="Times-Roman", fontSize=12, leading=18)
    body = serif if kind in ("experience", "relieving") else sans
    plain = ParagraphStyle("P", parent=body, alignment=0, spaceAfter=0)
    bold = ParagraphStyle("Bd", parent=sans, fontName="Helvetica-Bold", alignment=0)
    head = ParagraphStyle("H", parent=body, fontName="Times-Bold", fontSize=22, alignment=1, spaceAfter=22, leading=26)
    name, desig, dept = _esc(d["name"]), _esc(d["designation"]), _esc(d.get("department"))
    company = _esc(COMPANY_LEGAL_NAME)
    in_dept = f" in the {dept} department" if dept else ""
    code = f" (Employee ID: {_esc(d['employee_code'])})" if d.get("employee_code") else ""
    join, last = pretty_date(d.get("joining_date")), pretty_date(d.get("last_working_date"))
    loc = _esc(d.get("work_location") or "Nagercoil")
    date_line = Paragraph(f"Date: {pretty_date(d['letter_date'])}", ParagraphStyle("R", parent=plain, alignment=2))

    parts = []
    if kind in ("offer", "internship_offer"):
        addr = "<br/>".join(_esc(x.strip()) for x in (d.get("address") or "").splitlines() if x.strip())
        parts += [date_line, Spacer(1, 10), Paragraph(f"{name}" + (f",<br/>{addr}" if addr else ""), plain), Spacer(1, 14), Paragraph(f"Dear {name},", plain)]
        if kind == "offer":
            ctc = f"Your total annual CTC will be <b>INR {_esc(d['ctc'])}</b>. A detailed salary breakdown is provided in Annexure - A." if _money(d.get("ctc")) else (f"Your total annual CTC will be <b>INR {_esc(d['ctc'])}</b>." if d.get("ctc") else "Your compensation will be as communicated by the Company.")
            report = f" You will report to {_esc(d['reporting_to'])}." if d.get("reporting_to") else ""
            parts += [
                Paragraph(f"<b>Subject : Offer of Employment</b> - {desig} at {company}.", ParagraphStyle("Su", parent=plain, spaceBefore=4, spaceAfter=12)),
                Paragraph(f"We are pleased to extend an offer of employment to you for the position of {desig}{in_dept} with <b>{company}</b> (hereinafter referred to as the \"Company\"). This position is a regular, full-time role, based in our {loc} location.{report}", body),
                Paragraph("<b>Confidentiality:</b> Please note that the terms of employment detailed in this document and its annexures are confidential and should not be disclosed to third parties without prior approval from the Company.", body),
                Paragraph("<b>1. Compensation</b>", ParagraphStyle("C", parent=bold, spaceBefore=4, spaceAfter=6)),
                Paragraph(f"- <b>CTC:</b> {ctc}<br/>- <b>Benefits:</b> You are entitled to benefits per applicable Indian labor and employment laws, as well as those offered by {company}, which may be amended or terminated at the Company's discretion.", body),
                Paragraph("<b>2. Terms and Conditions of Employment:</b> Your employment with us will be governed by the terms and conditions outlined in Annexure - B.", body),
                Paragraph(f"<b>3. Commencement of Employment:</b> You are expected to start employment on <b>{join}</b>. This offer is valid until this date unless extended in writing by the Company.", body),
                Paragraph(f"<b>4. Work Environment:</b> As an employee working from the {loc} office, you are expected to maintain a professional and secure work environment. {company} will provide the necessary tools and software required for your role.", body),
                Paragraph("<b>5. Document Submission Requirements:</b> Please submit the documents as listed in Annexure - C upon commencement of employment.", body),
                Paragraph("<b>6. Equipment and Security :</b> You will be required to use Company-provided or approved software and tools to ensure data security. Any work-related documents or equipment must be securely managed and promptly returned to the Company upon termination of employment.", body),
                Paragraph(f"<b>7. Entire Agreement :</b> This offer letter, along with referenced annexures, supersedes any prior agreements and constitutes the full agreement between you and {company}. Any modifications must be in writing and signed by both parties.", body),
                Paragraph("<b>8. Confidentiality:</b> The employee must not disclose or discuss salary details or any internal information of the organization with clients or any unauthorized persons. Violation of this policy may lead to disciplinary action.", body),
                Paragraph(f"<b>9. Cooling-Off Period:</b> The employee agrees that after leaving the organization, they shall not directly or indirectly work with or provide services to any direct or indirect clients of {company} for a period of 12 months, unless prior written permission is obtained from the company.", body),
                Paragraph("<b>10. Probation Period:</b> The employee will be confirmed as a full-time employee upon successful completion of the initial period and project assignment, subject to company policies.", body),
                Spacer(1, 16),
                Paragraph("__________________________<br/>Signature " + name, plain),
                PageBreak(),
                Paragraph(f"To confirm your acceptance, please sign and return a copy of this offer. Your signed acceptance will serve as your formal Appointment Order once you join. We welcome you to {company} and look forward to a mutually rewarding association.", body),
            ]
        else:
            stipend = f"You will receive a stipend of <b>INR {_esc(d['ctc'])} per month</b>." if d.get("ctc") else "This is an unpaid internship."
            report = f" During the internship you will work under {_esc(d['reporting_to'])}." if d.get("reporting_to") else ""
            parts += [
                Paragraph(f"<b>Subject : Offer of Internship</b> - {desig} at {company}.", ParagraphStyle("Su", parent=plain, spaceBefore=4, spaceAfter=12)),
                Paragraph(f"We are pleased to offer you an internship as <b>{desig}</b>{in_dept} with <b>{company}</b> (hereinafter referred to as the \"Company\"), based in our {loc} location.{report}", body),
                Paragraph("<b>Confidentiality:</b> Please note that the terms of this internship are confidential and should not be disclosed to third parties without prior approval from the Company.", body),
                Paragraph(f"<b>1. Duration:</b> The internship runs from <b>{join}</b> to <b>{last}</b>.", body),
                Paragraph(f"<b>2. Stipend:</b> {stipend}", body),
                Paragraph("<b>3. Working Hours and Conduct:</b> You are expected to follow the company's working hours, leave, conduct and attendance policies, and to maintain a professional and secure work environment.", body),
                Paragraph("<b>4. Confidentiality of Information:</b> You must keep all company and client information confidential during and after the internship, and return all work-related documents and equipment when the internship ends.", body),
                Paragraph("<b>5. Document Submission Requirements:</b> Please submit the documents listed in Annexure - A on your first day.", body),
                Paragraph("<b>6. Nature of Internship:</b> This is a fixed-term internship and does not guarantee employment with the company. Either side may end it earlier with reasonable notice. On successful completion you will receive an Internship Certificate.", body),
                Paragraph("To confirm your acceptance, please sign and return a copy of this letter. We welcome you and look forward to working with you.", body),
            ]
        parts += [Spacer(1, 14)]
        sig = d.get("signatory_name") or "Authorized Signatory"
        if d.get("signatory_title"):
            sig += f" - {_esc(d['signatory_title'])}"
        parts += [KeepTogether([Paragraph(f"For {company},", plain), Spacer(1, 34), Paragraph("__________________________", plain), Paragraph(f"Signature {_esc(sig)}", plain),
                                Paragraph(f"({pretty_date(d['letter_date'])})", plain), Spacer(1, 18),
                                Paragraph("<b>Acceptance of " + ("Internship" if kind == "internship_offer" else "Offer") + f":</b> I have read and accept this {'internship' if kind == 'internship_offer' else 'offer of employment'}.", plain),
                                Spacer(1, 30), Paragraph("__________________________<br/>Signature " + name, plain)])]
        parts += _annexure_pages(body, bold, company, d, name, kind)
    else:
        if kind == "experience":
            parts += [Paragraph("Experience Letter", head), Paragraph("To Whomsoever It May Concern,", body),
                      Paragraph(f"This is to certify that <b>{name}</b>{code} was employed with {company} as <b>{desig}</b>{in_dept} from <b>{join}</b> to <b>{last}</b>.", body),
                      Paragraph(f"During their tenure, {name} carried out the responsibilities of the role diligently, worked well with colleagues and clients, and consistently showed commitment to the company's goals.", body),
                      Paragraph(f"We found <b>{name}</b> to be professional, reliable, and results-oriented. We wish them continued success in all their future endeavors.", body)]
        else:
            parts += [Paragraph("Relieving Letter", head), date_line, Paragraph("To Whomsoever It May Concern,", body),
                      Paragraph(f"This is to certify that <b>{name}</b>{code} was employed with {company} as <b>{desig}</b>{in_dept} from <b>{join}</b> to <b>{last}</b>.", body),
                      Paragraph(f"Their resignation has been accepted and they are relieved from their duties with effect from the close of working hours on <b>{last}</b>. All dues and company assets have been settled as per our records.", body),
                      Paragraph("We thank them for their contribution and wish them success in the future.", body)]
        sig = [Paragraph(f"For {company}", body), Spacer(1, 40)]
        if d.get("signatory_name"):
            sig.append(Paragraph(f"<b>{_esc(d['signatory_name'])}</b>", body))
        if d.get("signatory_title"):
            sig.append(Paragraph(_esc(d["signatory_title"]), body))
        if kind == "experience":
            sig.append(Paragraph(f"Date: {pretty_date(d['letter_date'])}", body))
        parts += [Spacer(1, 20), KeepTogether(sig)]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=135, bottomMargin=80, leftMargin=MARGIN_X, rightMargin=MARGIN_X, title=title, author="Sparkcurv HR Portal")
    doc.build(parts, onFirstPage=_chrome, onLaterPages=_chrome)
    buf.seek(0)
    return buf
