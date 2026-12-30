from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import OUTCOMES, Customer, Reminder, User
from app.schemas import ReminderCreate, ReminderOut
from app.services import today_ist

router = APIRouter(prefix="/api/customers/{customer_id}/reminders", tags=["reminders"])


# Days until the next follow-up when the staff does not pick a date.
DEFAULT_DAYS = {"not_picking": 1, "send_ledger": 1, "payment_done": 3, "dispute": 1}

_LABELS = {
    "payment_done": "Payment done",
    "not_picking": "Not picking up",
    "dispute": "Dispute",
    "send_ledger": "Ledger requested",
    "wrong_number": "Wrong number",
}


def _default_note(outcome: str, next_date: date | None, amount: float | None) -> str:
    if outcome == "will_pay":
        when = next_date.strftime("%d-%m-%Y") if next_date else ""
        amt = f" ₹{amount:,.0f}" if amount else ""
        return f"Will pay{amt} by {when}"
    return _LABELS[outcome]


def _get_active_customer(customer_id: int, db: Session) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None or customer.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@router.get("", response_model=list[ReminderOut])
def list_reminders(
    customer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Reminder]:
    _get_active_customer(customer_id, db)
    return (
        db.query(Reminder)
        .filter(Reminder.customer_id == customer_id, Reminder.deleted_at.is_(None))
        .order_by(Reminder.reminder_date.desc(), Reminder.id.desc())
        .all()
    )


@router.get("/deleted", response_model=list[ReminderOut])
def list_deleted_reminders(
    customer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Reminder]:
    _get_active_customer(customer_id, db)
    return (
        db.query(Reminder)
        .filter(Reminder.customer_id == customer_id, Reminder.deleted_at.isnot(None))
        .order_by(Reminder.deleted_at.desc())
        .all()
    )


@router.post("", response_model=ReminderOut, status_code=status.HTTP_201_CREATED)
def create_reminder(
    customer_id: int,
    payload: ReminderCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Reminder:
    _get_active_customer(customer_id, db)
    today = today_ist()
    outcome = payload.outcome
    if outcome is not None and outcome not in OUTCOMES:
        raise HTTPException(status_code=422, detail="Unknown outcome.")
    if payload.promise_amount is not None:
        if outcome != "will_pay":
            raise HTTPException(status_code=422, detail="Promise amount only goes with 'will pay'.")
        if payload.promise_amount <= 0:
            raise HTTPException(status_code=422, detail="Promise amount must be more than 0.")
    next_date = payload.next_date
    if outcome == "will_pay":
        if next_date is None:
            raise HTTPException(status_code=422, detail="Promised date is required.")
        if next_date < today or next_date > today + timedelta(days=60):
            raise HTTPException(status_code=422, detail="Promised date must be within 60 days.")
    elif outcome in DEFAULT_DAYS and next_date is None:
        next_date = today + timedelta(days=DEFAULT_DAYS[outcome])
    elif outcome == "wrong_number":
        next_date = None
    elif next_date is not None and (next_date <= today or next_date > today + timedelta(days=60)):
        raise HTTPException(
            status_code=422,
            detail="Next date must be after today and within 60 days.",
        )
    typed = (payload.notes or "").strip()
    if outcome in (None, "other"):
        if not typed:
            raise HTTPException(status_code=422, detail="Notes field is required.")
        notes = typed
    else:
        notes = _default_note(outcome, next_date, payload.promise_amount)
        if typed:
            notes = f"{notes}. {typed}"
    reminder = Reminder(
        customer_id=customer_id,
        reminder_date=today,
        notes=notes,
        next_date=next_date,
        created_by=user.id,
        outcome=outcome,
        promise_amount=payload.promise_amount,
        promise_status="pending" if outcome == "will_pay" else None,
    )
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    return reminder


@router.delete("/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reminder(
    customer_id: int,
    reminder_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> None:
    reminder = db.get(Reminder, reminder_id)
    if reminder is None or reminder.customer_id != customer_id:
        raise HTTPException(status_code=404, detail="Reminder not found")
    if reminder.deleted_at is not None:
        return
    reminder.deleted_at = datetime.now(UTC)
    db.commit()


@router.post("/{reminder_id}/restore", response_model=ReminderOut)
def restore_reminder(
    customer_id: int,
    reminder_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Reminder:
    reminder = db.get(Reminder, reminder_id)
    if reminder is None or reminder.customer_id != customer_id:
        raise HTTPException(status_code=404, detail="Reminder not found")
    if reminder.deleted_at is None:
        raise HTTPException(status_code=400, detail="Reminder is not deleted")
    reminder.deleted_at = None
    db.commit()
    db.refresh(reminder)
    return reminder
