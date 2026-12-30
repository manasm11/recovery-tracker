"""Feature 8 post-dated cheques — agent D."""

from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Alert, Cheque, Customer, Reminder, User
from app.services import today_ist

router = APIRouter(prefix="/api", tags=["cheques"])

ChequeStatus = Literal["pending", "deposited", "cleared", "bounced", "cancelled"]


class ChequeCreate(BaseModel):
    cheque_no: str = Field(default="", max_length=30)
    bank: str = Field(default="", max_length=80)
    amount: float = Field(gt=0)
    cheque_date: date
    notes: str = ""


class ChequePatch(BaseModel):
    status: ChequeStatus | None = None
    notes: str | None = None


class ChequeOut(BaseModel):
    id: int
    customer_id: int
    customer_name: str | None = None
    cheque_no: str
    bank: str
    amount: float
    cheque_date: date
    status: str
    notes: str
    created_at: datetime
    status_changed_at: datetime | None = None


def _out(c: Cheque, cust: Customer | None = None) -> ChequeOut:
    return ChequeOut(
        id=c.id, customer_id=c.customer_id, customer_name=cust.name if cust else None,
        cheque_no=c.cheque_no, bank=c.bank, amount=c.amount, cheque_date=c.cheque_date,
        status=c.status, notes=c.notes, created_at=c.created_at,
        status_changed_at=c.status_changed_at,
    )


def _active_customer(customer_id: int, db: Session) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None or customer.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@router.post(
    "/customers/{customer_id}/cheques",
    response_model=ChequeOut,
    status_code=status.HTTP_201_CREATED,
)
def create_cheque(
    customer_id: int,
    payload: ChequeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ChequeOut:
    customer = _active_customer(customer_id, db)
    cheque = Cheque(
        customer_id=customer_id,
        cheque_no=payload.cheque_no.strip(),
        bank=payload.bank.strip(),
        amount=payload.amount,
        cheque_date=payload.cheque_date,
        notes=payload.notes.strip(),
        created_by=user.id,
    )
    db.add(cheque)
    db.commit()
    db.refresh(cheque)
    return _out(cheque, customer)


@router.get("/customers/{customer_id}/cheques", response_model=list[ChequeOut])
def list_customer_cheques(
    customer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[ChequeOut]:
    customer = _active_customer(customer_id, db)
    rows = (
        db.query(Cheque)
        .filter(Cheque.customer_id == customer_id)
        .order_by(Cheque.cheque_date, Cheque.id)
        .all()
    )
    return [_out(c, customer) for c in rows]


@router.get("/cheques", response_model=list[ChequeOut])
def list_cheques(
    status_: str = Query(
        "pending", alias="status", pattern="^(pending|deposited|cleared|bounced|cancelled|all)$"
    ),
    due: str = Query("all", pattern="^(today|week|all)$"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[ChequeOut]:
    q = db.query(Cheque, Customer).join(Customer, Customer.id == Cheque.customer_id)
    q = q.filter(Customer.deleted_at.is_(None))
    if status_ != "all":
        q = q.filter(Cheque.status == status_)
    today = today_ist()
    if due == "today":
        q = q.filter(Cheque.cheque_date <= today)
    elif due == "week":
        q = q.filter(Cheque.cheque_date <= today + timedelta(days=7))
    rows = q.order_by(Cheque.cheque_date, Cheque.id).all()
    return [_out(c, cust) for c, cust in rows]


@router.patch("/cheques/{cheque_id}", response_model=ChequeOut)
def update_cheque(
    cheque_id: int,
    payload: ChequePatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ChequeOut:
    cheque = db.get(Cheque, cheque_id)
    if cheque is None:
        raise HTTPException(status_code=404, detail="Cheque not found")
    customer = db.get(Customer, cheque.customer_id)
    if customer is None or customer.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Customer not found")
    if payload.notes is not None:
        cheque.notes = payload.notes.strip()
    if payload.status is not None and payload.status != cheque.status:
        cheque.status = payload.status
        cheque.status_changed_at = datetime.now(UTC)
        if payload.status == "bounced":
            _on_bounce(db, cheque, customer, user)
    db.commit()
    db.refresh(cheque)
    return _out(cheque, customer)


def _on_bounce(db: Session, cheque: Cheque, customer: Customer, user: User) -> None:
    key = f"cheque:{cheque.id}:bounced"
    if db.query(Alert).filter(Alert.source_key == key).first() is None:
        db.add(
            Alert(
                kind="cheque_bounced",
                customer_id=customer.id,
                message=(
                    f"Cheque no {cheque.cheque_no} of Rs. {cheque.amount:,.0f} "
                    f"({cheque.bank}) from {customer.name} bounced."
                ),
                source_key=key,
            )
        )
    today = today_ist()
    db.add(
        Reminder(
            customer_id=customer.id,
            reminder_date=today,
            notes=f"[Cheque bounced] no {cheque.cheque_no}",
            next_date=today + timedelta(days=1),
            created_by=user.id,
            outcome="other",
        )
    )
