"""Pydantic models for the owner desk (escalations, disputes, holds, alerts)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, field_validator


def _clean(value: str) -> str:
    return (value or "").strip()


class EscalationCreate(BaseModel):
    customer_id: int
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        v = _clean(v)
        if not v or len(v) > 500:
            raise ValueError("reason must be 1-500 characters")
        return v


class EscalationHandle(BaseModel):
    note: str = ""
    next_date: date | None = None

    @field_validator("note")
    @classmethod
    def _note(cls, v: str) -> str:
        return _clean(v)


class EscalationReturn(BaseModel):
    note: str

    @field_validator("note")
    @classmethod
    def _note(cls, v: str) -> str:
        v = _clean(v)
        if not v:
            raise ValueError("note is required")
        return v


class EscalationOut(BaseModel):
    id: int
    customer_id: int
    customer_name: str | None = None
    raised_by: int | None = None
    raised_by_name: str | None = None
    reason: str
    raised_at: datetime
    status: str
    resolved_by: int | None = None
    resolved_by_name: str | None = None
    resolved_at: datetime | None = None
    resolution_note: str | None = None
    next_date: date | None = None
    balance: float | None = None
    overdue_amount: float | None = None


class DisputeCreate(BaseModel):
    customer_id: int
    kind: Literal["rate_difference", "breakage_expiry", "other"]
    amount: float | None = None
    bill_no: str | None = None
    notes: str
    assigned_role: Literal["owner", "accounts"] = "owner"

    @field_validator("notes")
    @classmethod
    def _notes(cls, v: str) -> str:
        v = _clean(v)
        if not v:
            raise ValueError("notes are required")
        return v

    @field_validator("bill_no")
    @classmethod
    def _bill(cls, v: str | None) -> str | None:
        v = _clean(v or "")
        return v[:40] or None


class DisputeResolve(BaseModel):
    resolution: str

    @field_validator("resolution")
    @classmethod
    def _res(cls, v: str) -> str:
        v = _clean(v)
        if not v:
            raise ValueError("resolution is required")
        return v


class DisputeOut(BaseModel):
    id: int
    customer_id: int
    customer_name: str | None = None
    kind: str
    amount: float | None = None
    bill_no: str | None = None
    notes: str
    assigned_role: str
    raised_by: int | None = None
    raised_by_name: str | None = None
    raised_at: datetime
    status: str
    resolved_by: int | None = None
    resolved_by_name: str | None = None
    resolved_at: datetime | None = None
    resolution: str | None = None


class HoldSet(BaseModel):
    on_hold: bool
    reason: str | None = None


class HoldOut(BaseModel):
    customer_id: int
    customer_name: str
    reason: str | None = None
    since: datetime | None = None
    set_by: int | None = None
    set_by_name: str | None = None
    balance: float | None = None
    overdue_amount: float | None = None


class AlertOut(BaseModel):
    id: int
    kind: str
    customer_id: int | None = None
    customer_name: str | None = None
    message: str
    created_at: datetime
    seen_at: datetime | None = None


class ReturnedEscalation(BaseModel):
    id: int
    customer_id: int
    customer_name: str | None = None
    resolution_note: str | None = None
    resolved_at: datetime | None = None


class OwnerSummary(BaseModel):
    open_escalations: int
    open_disputes: int
    on_hold: int
    unseen_alerts: int
    my_returned_7d: list[ReturnedEscalation]
