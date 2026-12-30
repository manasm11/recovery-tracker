"""Feature 1: escalate a customer to the owner."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin
from app.models import Customer, Escalation, Reminder, User
from app.schemas_owner import (
    EscalationCreate,
    EscalationHandle,
    EscalationOut,
    EscalationReturn,
)
from app.services import today_ist

router = APIRouter(prefix="/api/escalations", tags=["escalations"])

STATUS_FILTERS = {"open", "handled", "returned", "all"}


def _names(db: Session, ids: set[int | None]) -> dict[int, str]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    return {u.id: u.username for u in db.query(User).filter(User.id.in_(ids)).all()}


def escalation_out_list(db: Session, rows: list[Escalation]) -> list[EscalationOut]:
    users = _names(db, {x for e in rows for x in (e.raised_by, e.resolved_by)})
    custs = (
        {
            c.id: c
            for c in db.query(Customer).filter(Customer.id.in_({e.customer_id for e in rows})).all()
        }
        if rows
        else {}
    )
    out = []
    for e in rows:
        c = custs.get(e.customer_id)
        out.append(
            EscalationOut(
                id=e.id,
                customer_id=e.customer_id,
                customer_name=c.name if c else None,
                raised_by=e.raised_by,
                raised_by_name=users.get(e.raised_by),
                reason=e.reason,
                raised_at=e.raised_at,
                status=e.status,
                resolved_by=e.resolved_by,
                resolved_by_name=users.get(e.resolved_by),
                resolved_at=e.resolved_at,
                resolution_note=e.resolution_note,
                next_date=e.next_date,
                balance=c.balance if c else None,
                overdue_amount=c.overdue_amount if c else None,
            )
        )
    return out


def _get_open(db: Session, escalation_id: int) -> Escalation:
    esc = db.get(Escalation, escalation_id)
    if esc is None:
        raise HTTPException(404, "Escalation not found")
    if esc.status != "open":
        raise HTTPException(409, "Escalation is not open")
    return esc


@router.post("", response_model=EscalationOut)
def create_escalation(
    body: EscalationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> EscalationOut:
    cust = db.get(Customer, body.customer_id)
    if cust is None or cust.deleted_at is not None:
        raise HTTPException(404, "Customer not found")
    if cust.escalation_open:
        raise HTTPException(409, "Already with the owner")
    esc = Escalation(customer_id=cust.id, raised_by=user.id, reason=body.reason, status="open")
    db.add(esc)
    db.commit()
    db.refresh(esc)
    return escalation_out_list(db, [esc])[0]


@router.get("", response_model=list[EscalationOut])
def list_escalations(
    status: str = Query(default="open"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[EscalationOut]:
    if status not in STATUS_FILTERS:
        raise HTTPException(422, "status must be open, handled, returned or all")
    q = db.query(Escalation)
    if status != "all":
        q = q.filter(Escalation.status == status)
    if user.role != "admin":
        q = q.filter(Escalation.raised_by == user.id)
    rows = q.order_by(Escalation.raised_at.desc(), Escalation.id.desc()).all()
    return escalation_out_list(db, rows)


@router.post("/{escalation_id}/handle", response_model=EscalationOut)
def handle_escalation(
    escalation_id: int,
    body: EscalationHandle,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> EscalationOut:
    esc = _get_open(db, escalation_id)
    today = today_ist()
    if body.next_date is not None and not (today < body.next_date <= today + timedelta(days=60)):
        raise HTTPException(422, "next_date must be after today and within 60 days")
    esc.status = "handled"
    esc.resolved_by = admin.id
    esc.resolved_at = datetime.now(UTC)
    esc.resolution_note = body.note
    esc.next_date = body.next_date
    if body.next_date is not None:
        db.add(
            Reminder(
                customer_id=esc.customer_id,
                reminder_date=today,
                notes="[Owner] " + body.note,
                next_date=body.next_date,
                created_by=admin.id,
                outcome="other",
            )
        )
    db.commit()
    db.refresh(esc)
    return escalation_out_list(db, [esc])[0]


@router.post("/{escalation_id}/return", response_model=EscalationOut)
def return_escalation(
    escalation_id: int,
    body: EscalationReturn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> EscalationOut:
    esc = _get_open(db, escalation_id)
    esc.status = "returned"
    esc.resolved_by = admin.id
    esc.resolved_at = datetime.now(UTC)
    esc.resolution_note = body.note
    db.commit()
    db.refresh(esc)
    return escalation_out_list(db, [esc])[0]
