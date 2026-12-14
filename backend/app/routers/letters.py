"""Offer letter, relieving letter and experience certificate (``/api/letters``). Only people with the Admin role (superadmins included) can create them."""

import re
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.core.security import get_current_user, is_superadmin
from app.services.letters_pdf import LETTER_TYPES, generate_letter_pdf


letters_router = APIRouter(prefix="/letters")


class LetterRequest(BaseModel):
    type: str
    name: str
    designation: str
    department: str = ""
    employee_code: str = ""
    letter_date: str
    joining_date: str = ""
    last_working_date: str = ""
    ctc: str = ""
    reporting_to: str = ""
    address: str = ""
    work_location: str = ""
    signatory_name: str = ""
    signatory_title: str = ""


def _date(value: str, label: str, required: bool) -> str:
    if not value:
        if required:
            raise HTTPException(status_code=400, detail=f"{label} is required")
        return ""
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{label} must be a valid date")
    return value


async def require_letter_access(request: Request) -> dict:
    user = await get_current_user(request)
    if is_superadmin(user) or user.get("stored_role") == "admin":
        return user
    raise HTTPException(status_code=403, detail="Only admins can create letters")


@letters_router.post("/generate")
async def generate_letter(body: LetterRequest, request: Request):
    await require_letter_access(request)
    if body.type not in LETTER_TYPES:
        raise HTTPException(status_code=400, detail="Unknown letter type")
    data = body.model_dump()
    for key in ("name", "designation"):
        data[key] = data[key].strip()
        if not data[key]:
            raise HTTPException(status_code=400, detail=f"{key.capitalize()} is required")
    for key in ("department", "employee_code", "ctc", "reporting_to", "work_location", "signatory_name", "signatory_title"):
        data[key] = data[key].strip()[:120]
    data["address"] = data["address"].strip()[:300]
    ended = body.type != "offer"          # an internship has a start and an end date
    intern = body.type.startswith("internship")
    data["letter_date"] = _date(body.letter_date, "Letter date", True)
    data["joining_date"] = _date(body.joining_date, "Start date" if intern else "Joining date", True)
    data["last_working_date"] = _date(body.last_working_date, "End date" if intern else "Last working day", ended)
    if ended and data["last_working_date"] < data["joining_date"]:
        raise HTTPException(status_code=400, detail="End date can't be before the start date" if intern else "Last working day can't be before the joining date")
    pdf = generate_letter_pdf(body.type, data)
    safe = re.sub(r"[^A-Za-z0-9]+", "_", data["name"]).strip("_") or "employee"
    return StreamingResponse(pdf, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename={body.type}_letter_{safe}.pdf"})
