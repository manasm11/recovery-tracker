"""Features 3/4/11: open bills, receipts, promises and the customer timeline (agent B).

All dates are the shop's (IST) dates; "today" is services.today_ist().
"""

from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.marg_utils import as_utc, format_day, format_inr, ist_date, ist_midnight
from app.models import (
    Customer,
    Dispute,
    Escalation,
    OpenBill,
    Receipt,
    Reminder,
    TimelineEvent,
    User,
)
from app.services import today_ist

router = APIRouter(prefix="/api", tags=["insights"])

OUTCOME_LABELS = {
    "payment_done": "Payment done",
    "will_pay": "Will pay",
    "not_picking": "Not picking",
    "dispute": "Dispute",
    "send_ledger": "Send ledger",
    "wrong_number": "Wrong number",
    "other": "Other",
}
DISPUTE_LABELS = {
    "rate_difference": "Rate difference",
    "breakage_expiry": "Breakage/expiry",
    "other": "Other",
}


# ---------------------------------------------------------------- response models
class OpenBillOut(BaseModel):
    id: int
    bill_no: str
    bill_date: date
    amount: float
    balance: float
    age_days: int
    overdue: bool  # unpaid and age_days > the customer's credit days


class ReceiptOut(BaseModel):
    id: int
    receipt_date: date
    amount: float
    voucher: str
    narration: str


class ReceiptsOut(BaseModel):
    receipts: list[ReceiptOut]  # newest first
    since_last_call: list[ReceiptOut]  # dated after the newest call's date, newest first
    last_call_date: date | None


class TimelineItemOut(BaseModel):
    ts: datetime
    kind: str  # call, receipt, sale, whatsapp_in, whatsapp_out, missed_call, escalation, dispute
    summary: str
    by: str | None = None


class PromiseOut(BaseModel):
    id: int  # the reminder id
    customer_id: int
    customer_name: str
    amount: float | None
    promised_on: date  # reminder_date
    pay_by: date | None  # next_date
    by: str | None  # user name of the caller
    status: str  # pending, kept, broken


# ---------------------------------------------------------------- helpers
def _active_customer(db: Session, customer_id: int) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None or customer.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


def _usernames(db: Session, ids: set[int | None]) -> dict[int, str]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    rows = db.execute(select(User.id, User.username).where(User.id.in_(wanted)))
    return {uid: name for uid, name in rows}


def _receipt_out(r: Receipt) -> ReceiptOut:
    return ReceiptOut(
        id=r.id,
        receipt_date=r.receipt_date,
        amount=r.amount,
        voucher=r.voucher,
        narration=r.narration,
    )


def _call_summary(r: Reminder) -> str:
    parts = []
    label = OUTCOME_LABELS.get(r.outcome or "")
    if r.outcome == "will_pay":
        text = "Will pay"
        if r.promise_amount:
            text += f" ₹{format_inr(r.promise_amount)}"
        if r.next_date:
            text += f" by {format_day(r.next_date)}"
        parts.append(text)
    elif label:
        parts.append(label)
    if r.notes and r.notes.strip():
        parts.append(r.notes.strip())
    return " · ".join(parts) or "Call"


def _call_ts(r: Reminder) -> datetime:
    """When the call was logged; noon IST of reminder_date when it was entered on another day."""
    created = as_utc(r.created_at)
    if created is not None and ist_date(created) == r.reminder_date:
        return created
    return ist_midnight(r.reminder_date, hour=12)


# ---------------------------------------------------------------- open bills
@router.get("/customers/{customer_id}/open-bills", response_model=list[OpenBillOut])
def open_bills(
    customer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[OpenBillOut]:
    customer = _active_customer(db, customer_id)
    today = today_ist()
    credit = customer.credit_days
    if credit is None:
        credit = get_settings().default_credit_days
    bills = db.scalars(
        select(OpenBill)
        .where(OpenBill.customer_id == customer_id)
        .order_by(OpenBill.bill_date.asc(), OpenBill.id.asc())
    ).all()
    out = []
    for b in bills:
        age = (today - b.bill_date).days
        out.append(
            OpenBillOut(
                id=b.id,
                bill_no=b.bill_no,
                bill_date=b.bill_date,
                amount=b.amount,
                balance=b.balance,
                age_days=age,
                overdue=b.balance > 0 and age > credit,
            )
        )
    return out


# ---------------------------------------------------------------- receipts
@router.get("/customers/{customer_id}/receipts", response_model=ReceiptsOut)
def receipts(
    customer_id: int,
    limit: int = Query(default=20, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ReceiptsOut:
    _active_customer(db, customer_id)
    newest_first = (Receipt.receipt_date.desc(), Receipt.id.desc())
    rows = db.scalars(
        select(Receipt)
        .where(Receipt.customer_id == customer_id)
        .order_by(*newest_first)
        .limit(limit)
    ).all()
    last_call = db.scalar(
        select(func.max(Reminder.reminder_date)).where(
            Reminder.customer_id == customer_id, Reminder.deleted_at.is_(None)
        )
    )
    since: list[Receipt] = []
    if last_call is not None:
        since = list(
            db.scalars(
                select(Receipt)
                .where(Receipt.customer_id == customer_id, Receipt.receipt_date > last_call)
                .order_by(*newest_first)
                .limit(limit)
            ).all()
        )
    return ReceiptsOut(
        receipts=[_receipt_out(r) for r in rows],
        since_last_call=[_receipt_out(r) for r in since],
        last_call_date=last_call,
    )


# ---------------------------------------------------------------- timeline
@router.get("/customers/{customer_id}/timeline", response_model=list[TimelineItemOut])
def timeline(
    customer_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[TimelineItemOut]:
    """Calls, receipts, Marg/WhatsApp events, escalations and disputes, newest first."""
    _active_customer(db, customer_id)
    calls = db.scalars(
        select(Reminder)
        .where(Reminder.customer_id == customer_id, Reminder.deleted_at.is_(None))
        .order_by(Reminder.reminder_date.desc(), Reminder.id.desc())
        .limit(limit)
    ).all()
    paid = db.scalars(
        select(Receipt)
        .where(Receipt.customer_id == customer_id)
        .order_by(Receipt.receipt_date.desc(), Receipt.id.desc())
        .limit(limit)
    ).all()
    events = db.scalars(
        select(TimelineEvent)
        .where(TimelineEvent.customer_id == customer_id)
        .order_by(TimelineEvent.ts.desc(), TimelineEvent.id.desc())
        .limit(limit)
    ).all()
    escalations = db.scalars(
        select(Escalation)
        .where(Escalation.customer_id == customer_id)
        .order_by(Escalation.raised_at.desc())
        .limit(limit)
    ).all()
    disputes = db.scalars(
        select(Dispute)
        .where(Dispute.customer_id == customer_id)
        .order_by(Dispute.raised_at.desc())
        .limit(limit)
    ).all()
    names = _usernames(
        db,
        {r.created_by for r in calls}
        | {e.raised_by for e in escalations}
        | {d.raised_by for d in disputes},
    )

    items: list[tuple[datetime, int, TimelineItemOut]] = []

    def add(ts: datetime, kind: str, summary: str, by: str | None, tie: int) -> None:
        aware = as_utc(ts)
        items.append((aware, tie, TimelineItemOut(ts=aware, kind=kind, summary=summary, by=by)))

    for r in calls:
        add(_call_ts(r), "call", _call_summary(r), names.get(r.created_by), r.id)
    for rc in paid:
        text = f"Receipt ₹{format_inr(rc.amount)}"
        if rc.voucher:
            text += f" · {rc.voucher}"
        if rc.narration:
            text += f" · {rc.narration}"
        add(ist_midnight(rc.receipt_date), "receipt", text, None, rc.id)
    for ev in events:
        add(ev.ts, ev.kind, ev.summary, None, ev.id)
    for e in escalations:
        text = f"Escalated: {e.reason}"
        if e.status != "open":
            text += f" ({e.status})"
        add(e.raised_at, "escalation", text, names.get(e.raised_by), e.id)
    for d in disputes:
        text = f"Dispute: {DISPUTE_LABELS.get(d.kind, d.kind)}"
        if d.amount:
            text += f" ₹{format_inr(d.amount)}"
        if d.bill_no:
            text += f" · bill {d.bill_no}"
        if d.notes:
            text += f" · {d.notes}"
        if d.status != "open":
            text += f" ({d.status})"
        add(d.raised_at, "dispute", text, names.get(d.raised_by), d.id)

    items.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return [item for _, _, item in items[:limit]]


# ---------------------------------------------------------------- promises
@router.get("/promises", response_model=list[PromiseOut])
def promises(
    status: Literal["due", "broken", "kept"] = Query(default="due"),
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[PromiseOut]:
    """due: pending promises whose pay-by date is today or earlier, oldest first.
    broken / kept: those whose pay-by date (else the promise date) is in the last `days`
    days, newest first."""
    today = today_ist()
    q = (
        select(Reminder, Customer.name)
        .join(Customer, Reminder.customer_id == Customer.id)
        .where(
            Reminder.deleted_at.is_(None),
            Customer.deleted_at.is_(None),
            Reminder.outcome == "will_pay",
        )
    )
    if status == "due":
        q = q.where(
            or_(Reminder.promise_status.is_(None), Reminder.promise_status == "pending"),
            Reminder.next_date.is_not(None),
            Reminder.next_date <= today,
        ).order_by(Reminder.next_date.asc(), Reminder.id.asc())
    else:
        pay_by = func.coalesce(Reminder.next_date, Reminder.reminder_date)
        q = q.where(
            Reminder.promise_status == status,
            pay_by >= today - timedelta(days=days),
        ).order_by(pay_by.desc(), Reminder.id.desc())
    rows = db.execute(q).all()
    names = _usernames(db, {r.created_by for r, _ in rows})
    return [
        PromiseOut(
            id=r.id,
            customer_id=r.customer_id,
            customer_name=customer_name,
            amount=r.promise_amount,
            promised_on=r.reminder_date,
            pay_by=r.next_date,
            by=names.get(r.created_by),
            status=r.promise_status or "pending",
        )
        for r, customer_name in rows
    ]
