from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.models import Customer
from app.schemas import CustomerStatus

IST = ZoneInfo("Asia/Kolkata")


def today_ist() -> date:
    """The shop's calendar date (the server runs in UTC; date.today() is off before 05:30)."""
    return datetime.now(IST).date()


def has_open_escalation(customer: Customer) -> bool:
    return any(e.status == "open" for e in customer.escalations)


def has_open_dispute(customer: Customer) -> bool:
    return any(d.status == "open" for d in customer.disputes)


def customer_v2_fields(customer: Customer) -> dict:
    """The v2 CustomerOut fields, read from the model."""
    return {
        "marg_code": customer.marg_code,
        "area": customer.area,
        "marg_synced_at": customer.marg_synced_at,
        "credit_days": customer.credit_days,
        "overdue_amount": customer.overdue_amount,
        "oldest_due_days": customer.oldest_due_days,
        "aging_0_30": customer.aging_0_30,
        "aging_31_60": customer.aging_31_60,
        "aging_61_90": customer.aging_61_90,
        "aging_90_plus": customer.aging_90_plus,
        "last_receipt_date": customer.last_receipt_date,
        "last_receipt_amount": customer.last_receipt_amount,
        "assigned_to": customer.assigned_to,
        "on_hold": bool(customer.on_hold),
        "hold_reason": customer.hold_reason,
        "hold_set_at": customer.hold_set_at,
        "escalation_open": has_open_escalation(customer),
        "dispute_open": has_open_dispute(customer),
    }


def compute_status(customer: Customer, today: date) -> CustomerStatus:
    """Derive a customer's follow-up status from their reminder history.

    The reminders relationship is ordered by reminder_date desc, so the first
    element (if any) is the most recent reminder.
    """
    reminders = [r for r in customer.reminders if r.deleted_at is None]
    count = len(reminders)

    if count == 0:
        status = "never_contacted"
        last_reminder_date = None
        next_date = None
        last_notes = None
    else:
        latest = reminders[0]
        last_reminder_date = latest.reminder_date
        next_date = latest.next_date
        last_notes = latest.notes
        if next_date is None:
            status = "no_followup"
        elif next_date < today:
            status = "overdue"
        elif next_date == today:
            status = "due_today"
        else:
            status = "upcoming"

    return CustomerStatus(
        **customer_v2_fields(customer),
        id=customer.id,
        name=customer.name,
        phone=customer.phone,
        created_at=customer.created_at,
        deleted_at=customer.deleted_at,
        balance=customer.balance,
        monopoly_flag=bool(customer.monopoly_flag),
        last_reminder_date=last_reminder_date,
        next_date=next_date,
        last_notes=last_notes,
        reminders_count=count,
        status=status,
    )
