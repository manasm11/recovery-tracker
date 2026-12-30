"""Feature 10: disputes (rate difference, breakage/expiry credit notes)."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin
from app.models import Customer, Dispute, User
from app.routers.escalations import _names
from app.schemas_owner import DisputeCreate, DisputeOut, DisputeResolve

router = APIRouter(prefix="/api/disputes", tags=["disputes"])


def dispute_out_list(db: Session, rows: list[Dispute]) -> list[DisputeOut]:
    users = _names(db, {x for d in rows for x in (d.raised_by, d.resolved_by)})
    custs = (
        {
            c.id: c.name
            for c in db.query(Customer).filter(Customer.id.in_({d.customer_id for d in rows})).all()
        }
        if rows
        else {}
    )
    return [
        DisputeOut(
            id=d.id,
            customer_id=d.customer_id,
            customer_name=custs.get(d.customer_id),
            kind=d.kind,
            amount=d.amount,
            bill_no=d.bill_no,
            notes=d.notes,
            assigned_role=d.assigned_role,
            raised_by=d.raised_by,
            raised_by_name=users.get(d.raised_by),
            raised_at=d.raised_at,
            status=d.status,
            resolved_by=d.resolved_by,
            resolved_by_name=users.get(d.resolved_by),
            resolved_at=d.resolved_at,
            resolution=d.resolution,
        )
        for d in rows
    ]


@router.post("", response_model=DisputeOut)
def create_dispute(
    body: DisputeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DisputeOut:
    cust = db.get(Customer, body.customer_id)
    if cust is None or cust.deleted_at is not None:
        raise HTTPException(404, "Customer not found")
    d = Dispute(
        customer_id=cust.id,
        kind=body.kind,
        amount=body.amount,
        bill_no=body.bill_no,
        notes=body.notes,
        assigned_role=body.assigned_role,
        raised_by=user.id,
        status="open",
    )
    db.add(d)
    db.commit()
    db.refresh(d)
    return dispute_out_list(db, [d])[0]


@router.get("", response_model=list[DisputeOut])
def list_disputes(
    status: str = Query(default="open"),
    assigned_role: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[DisputeOut]:
    if status not in {"open", "resolved", "all"}:
        raise HTTPException(422, "status must be open, resolved or all")
    q = db.query(Dispute)
    if status != "all":
        q = q.filter(Dispute.status == status)
    if assigned_role:
        q = q.filter(Dispute.assigned_role == assigned_role)
    return dispute_out_list(db, q.order_by(Dispute.raised_at.desc(), Dispute.id.desc()).all())


@router.post("/{dispute_id}/resolve", response_model=DisputeOut)
def resolve_dispute(
    dispute_id: int,
    body: DisputeResolve,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> DisputeOut:
    d = db.get(Dispute, dispute_id)
    if d is None:
        raise HTTPException(404, "Dispute not found")
    if d.status != "open":
        raise HTTPException(409, "Dispute is already resolved")
    d.status = "resolved"
    d.resolved_by = admin.id
    d.resolved_at = datetime.now(UTC)
    d.resolution = body.resolution
    db.commit()
    db.refresh(d)
    return dispute_out_list(db, [d])[0]
