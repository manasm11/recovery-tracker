"""Feature 9: hold orders + alerts, plus the owner summary and per-customer history."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin
from app.models import Alert, Customer, Dispute, Escalation, User
from app.routers.disputes import dispute_out_list
from app.routers.escalations import _names, escalation_out_list
from app.schemas_owner import (
    AlertOut,
    DisputeOut,
    EscalationOut,
    HoldOut,
    HoldSet,
    OwnerSummary,
    ReturnedEscalation,
)

router = APIRouter(prefix="/api", tags=["holds"])


def _active_customer(db: Session, customer_id: int) -> Customer:
    cust = db.get(Customer, customer_id)
    if cust is None or cust.deleted_at is not None:
        raise HTTPException(404, "Customer not found")
    return cust


# ---- hold orders ----
@router.patch("/customers/{customer_id}/hold")
def set_hold(
    customer_id: int,
    body: HoldSet,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    cust = _active_customer(db, customer_id)
    if body.on_hold:
        reason = (body.reason or "").strip()
        if not reason:
            raise HTTPException(422, "A reason is required to hold orders")
        cust.on_hold = 1
        cust.hold_reason = reason
        cust.hold_set_at = datetime.now(UTC)
        cust.hold_set_by = admin.id
    else:
        cust.on_hold = 0
        cust.hold_reason = None
        cust.hold_set_at = None
        cust.hold_set_by = None
    db.commit()
    return {"customer_id": cust.id, "on_hold": bool(cust.on_hold)}


@router.get("/holds", response_model=list[HoldOut])
def list_holds(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> list[HoldOut]:
    rows = (
        db.query(Customer)
        .filter(Customer.on_hold == 1, Customer.deleted_at.is_(None))
        .order_by(Customer.hold_set_at.desc(), Customer.name.asc())
        .all()
    )
    users = _names(db, {c.hold_set_by for c in rows})
    return [
        HoldOut(
            customer_id=c.id,
            customer_name=c.name,
            reason=c.hold_reason,
            since=c.hold_set_at,
            set_by=c.hold_set_by,
            set_by_name=users.get(c.hold_set_by),
            balance=c.balance,
            overdue_amount=c.overdue_amount,
        )
        for c in rows
    ]


# ---- per-customer history ----
@router.get("/customers/{customer_id}/escalations", response_model=list[EscalationOut])
def customer_escalations(
    customer_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> list[EscalationOut]:
    cust = db.get(Customer, customer_id)
    if cust is None:
        raise HTTPException(404, "Customer not found")
    rows = (
        db.query(Escalation)
        .filter(Escalation.customer_id == customer_id)
        .order_by(Escalation.raised_at.desc(), Escalation.id.desc())
        .all()
    )
    return escalation_out_list(db, rows)


@router.get("/customers/{customer_id}/disputes", response_model=list[DisputeOut])
def customer_disputes(
    customer_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> list[DisputeOut]:
    cust = db.get(Customer, customer_id)
    if cust is None:
        raise HTTPException(404, "Customer not found")
    rows = (
        db.query(Dispute)
        .filter(Dispute.customer_id == customer_id)
        .order_by(Dispute.raised_at.desc(), Dispute.id.desc())
        .all()
    )
    return dispute_out_list(db, rows)


# ---- alerts ----
def _alert_out(db: Session, rows: list[Alert]) -> list[AlertOut]:
    ids = {a.customer_id for a in rows if a.customer_id is not None}
    names = (
        {c.id: c.name for c in db.query(Customer).filter(Customer.id.in_(ids)).all()} if ids else {}
    )
    return [
        AlertOut(
            id=a.id,
            kind=a.kind,
            customer_id=a.customer_id,
            customer_name=names.get(a.customer_id),
            message=a.message,
            created_at=a.created_at,
            seen_at=a.seen_at,
        )
        for a in rows
    ]


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(
    unseen: bool = Query(default=True),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[AlertOut]:
    q = db.query(Alert)
    if unseen:
        q = q.filter(Alert.seen_at.is_(None))
    return _alert_out(db, q.order_by(Alert.created_at.desc(), Alert.id.desc()).limit(500).all())


@router.post("/alerts/seen-all")
def mark_all_seen(
    db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict[str, int]:
    now = datetime.now(UTC)
    n = (
        db.query(Alert)
        .filter(Alert.seen_at.is_(None))
        .update({Alert.seen_at: now, Alert.seen_by: admin.id}, synchronize_session=False)
    )
    db.commit()
    return {"marked": n}


@router.post("/alerts/{alert_id}/seen", response_model=AlertOut)
def mark_seen(
    alert_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> AlertOut:
    a = db.get(Alert, alert_id)
    if a is None:
        raise HTTPException(404, "Alert not found")
    if a.seen_at is None:
        a.seen_at = datetime.now(UTC)
        a.seen_by = admin.id
        db.commit()
        db.refresh(a)
    return _alert_out(db, [a])[0]


# ---- summary ----
@router.get("/owner/summary", response_model=OwnerSummary)
def owner_summary(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> OwnerSummary:
    active = Customer.deleted_at.is_(None)
    open_esc = (
        db.query(Escalation)
        .join(Customer, Customer.id == Escalation.customer_id)
        .filter(Escalation.status == "open", active)
        .count()
    )
    open_dis = (
        db.query(Dispute)
        .join(Customer, Customer.id == Dispute.customer_id)
        .filter(Dispute.status == "open", active)
        .count()
    )
    on_hold = db.query(Customer).filter(Customer.on_hold == 1, active).count()
    unseen = db.query(Alert).filter(Alert.seen_at.is_(None)).count()
    since = datetime.now(UTC) - timedelta(days=7)
    mine = (
        db.query(Escalation, Customer.name)
        .join(Customer, Customer.id == Escalation.customer_id)
        .filter(
            Escalation.status == "returned",
            Escalation.raised_by == user.id,
            Escalation.resolved_at >= since,
            active,
        )
        .order_by(Escalation.resolved_at.desc())
        .all()
    )
    return OwnerSummary(
        open_escalations=open_esc,
        open_disputes=open_dis,
        on_hold=on_hold,
        unseen_alerts=unseen,
        my_returned_7d=[
            ReturnedEscalation(
                id=e.id,
                customer_id=e.customer_id,
                customer_name=name,
                resolution_note=e.resolution_note,
                resolved_at=e.resolved_at,
            )
            for e, name in mine
        ],
    )
