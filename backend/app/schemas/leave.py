"""Pydantic request models for leave requests and leave balances."""

from typing import Literal, Optional

from pydantic import BaseModel


class LeaveRequest(BaseModel):
    leave_type: Literal["earned", "sick", "marriage", "maternity", "paternity", "bereavement", "loss_of_pay"]
    start_date: str
    end_date: str
    reason: str
    is_half_day: bool = False
    half_day_slot: Optional[Literal["morning", "afternoon"]] = None


# ── Leave Balance ─────────────────────────────────────────────────────────────
class LeaveBalanceUpdate(BaseModel):
    sick_leave: Optional[float] = None
    marriage_leave: Optional[float] = None
    earned_leave: Optional[float] = None
    loss_of_pay: Optional[float] = None
    permission_hours: Optional[float] = None
    wfh_limit: Optional[int] = None
