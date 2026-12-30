from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.ledger_parser import parse_ledger
from app.models import Customer, User
from app.schemas import (
    CustomerCreate,
    CustomerStatus,
    CustomerUpdate,
    CustomerWithReminders,
    DeletedCustomerOut,
    ImportedCustomerInfo,
    ImportRequest,
    ImportResult,
    PaginatedCustomers,
)
from app.services import compute_status, today_ist

router = APIRouter(prefix="/api/customers", tags=["customers"])

PURGE_DAYS = 365


def _active_query(db: Session):
    return db.query(Customer).filter(Customer.deleted_at.is_(None))


@router.get("/deleted", response_model=list[DeletedCustomerOut])
def list_deleted_customers(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[DeletedCustomerOut]:
    customers = (
        db.query(Customer)
        .filter(Customer.deleted_at.isnot(None))
        .order_by(Customer.deleted_at.desc())
        .all()
    )
    now = datetime.now(UTC)
    result = []
    for c in customers:
        days_passed = (now - c.deleted_at).days
        days_left = max(0, PURGE_DAYS - days_passed)
        result.append(
            DeletedCustomerOut(
                id=c.id,
                name=c.name,
                phone=c.phone,
                created_at=c.created_at,
                deleted_at=c.deleted_at,
                balance=c.balance,
                days_until_purge=days_left,
            )
        )
    return result


@router.get("", response_model=PaginatedCustomers)
def list_customers(
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    order_flag: bool | None = Query(default=None),
    assigned_to: str | None = Query(default=None, pattern=r"^(me|none|\d+)$"),
    area: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PaginatedCustomers:
    query = _active_query(db)
    if assigned_to == "me":
        query = query.filter(Customer.assigned_to == user.id)
    elif assigned_to == "none":
        query = query.filter(Customer.assigned_to.is_(None))
    elif assigned_to:
        query = query.filter(Customer.assigned_to == int(assigned_to))
    if area:
        query = query.filter(Customer.area == area)
    if search:
        like = f"%{search.strip()}%"
        query = query.filter((Customer.name.ilike(like)) | (Customer.phone.ilike(like)))
    if order_flag is not None:
        query = query.filter(Customer.monopoly_flag == (1 if order_flag else 0))
    query = query.order_by(Customer.name.asc())

    if status_filter:
        # Status requires computing for all matching customers then filtering
        customers = query.all()
        today = today_ist()
        results = [compute_status(c, today) for c in customers]
        results = [r for r in results if r.status == status_filter]
        total = len(results)
        page = results[offset : offset + limit]
    else:
        # No status filter: paginate at DB level for speed
        total = query.count()
        customers = query.offset(offset).limit(limit).all()
        today = today_ist()
        page = [compute_status(c, today) for c in customers]

    return PaginatedCustomers(items=page, total=total)


@router.post("", response_model=CustomerStatus, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CustomerStatus:
    customer = Customer(
        name=payload.name.strip(), phone=payload.phone.strip(), created_by=user.id
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return compute_status(customer, today_ist())


@router.get("/{customer_id}", response_model=CustomerWithReminders)
def get_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None or customer.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@router.patch("/{customer_id}", response_model=CustomerStatus)
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> CustomerStatus:
    customer = db.get(Customer, customer_id)
    if customer is None or customer.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Customer not found")
    if payload.name is not None:
        customer.name = payload.name.strip()
    if payload.phone is not None:
        customer.phone = payload.phone.strip()
    if payload.balance is not None:
        customer.balance = payload.balance
    db.commit()
    db.refresh(customer)
    return compute_status(customer, today_ist())


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> None:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    if customer.deleted_at is not None:
        return
    customer.deleted_at = datetime.now(UTC)
    customer.deleted_reason = "manual"  # the Marg sync never restores these
    db.commit()


@router.post("/{customer_id}/restore", response_model=CustomerStatus)
def restore_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> CustomerStatus:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    if customer.deleted_at is None:
        raise HTTPException(status_code=400, detail="Customer is not deleted")
    customer.deleted_at = None
    customer.deleted_reason = None
    db.commit()
    db.refresh(customer)
    return compute_status(customer, today_ist())


@router.patch("/{customer_id}/monopoly-flag", response_model=CustomerStatus)
def toggle_monopoly_flag(
    customer_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CustomerStatus:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can set monopoly flag")
    customer = db.get(Customer, customer_id)
    if customer is None or customer.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer.monopoly_flag = not customer.monopoly_flag
    db.commit()
    db.refresh(customer)
    return compute_status(customer, today_ist())


@router.post("/import", response_model=ImportResult)
def import_customers(
    payload: ImportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ImportResult:
    summary = parse_ledger(payload.text)

    imported: list[ImportedCustomerInfo] = []
    skipped_dup: list[ImportedCustomerInfo] = []
    restored: list[ImportedCustomerInfo] = []
    soft_deleted: list[ImportedCustomerInfo] = []

    # Build lookup of ALL customers (active + soft-deleted) by normalized name
    all_customers: dict[str, Customer] = {
        row.name.strip().upper(): row
        for row in db.query(Customer).all()
    }

    # Track which normalized names appear in the import
    imported_names: set[str] = set()

    for entry in summary.debit_entries:
        norm = entry.name.strip().upper()
        imported_names.add(norm)
        if entry.amount <= 0:
            # Zero or negative debit balance → soft-delete if active
            if norm in all_customers and all_customers[norm].deleted_at is None:
                all_customers[norm].deleted_at = datetime.now(UTC)
                all_customers[norm].balance = entry.amount
                soft_deleted.append(ImportedCustomerInfo(name=entry.name, amount=entry.amount))
            continue
        if norm in all_customers:
            existing = all_customers[norm]
            existing.balance = entry.amount
            if existing.deleted_at is not None:
                # Restore soft-deleted customer
                existing.deleted_at = None
                restored.append(ImportedCustomerInfo(name=entry.name, amount=entry.amount))
            else:
                skipped_dup.append(ImportedCustomerInfo(name=entry.name, amount=entry.amount))
            continue
        customer = Customer(
            name=entry.name.strip(),
            phone="",
            created_by=user.id,
            balance=entry.amount,
        )
        db.add(customer)
        all_customers[norm] = customer
        imported.append(ImportedCustomerInfo(name=entry.name, amount=entry.amount))

    # Soft-delete active customers that appear as credit entries
    for entry in summary.credit_entries:
        norm = entry.name.strip().upper()
        imported_names.add(norm)
        if norm in all_customers and all_customers[norm].deleted_at is None:
            all_customers[norm].deleted_at = datetime.now(UTC)
            all_customers[norm].balance = -entry.amount
            soft_deleted.append(ImportedCustomerInfo(name=entry.name, amount=entry.amount))

    # Soft-delete active customers not present in the import list at all
    for norm, cust in all_customers.items():
        if cust.deleted_at is None and norm not in imported_names:
            cust.deleted_at = datetime.now(UTC)
            soft_deleted.append(ImportedCustomerInfo(name=cust.name, amount=cust.balance or 0))

    db.commit()

    return ImportResult(
        imported=len(imported),
        duplicates=len(skipped_dup),
        credit_skipped=len(summary.credit_entries),
        total_parsed=summary.total_parsed,
        restored=len(restored),
        soft_deleted=len(soft_deleted),
        names_imported=imported,
        names_skipped_credit=[
            ImportedCustomerInfo(name=e.name, amount=e.amount)
            for e in summary.credit_entries
        ],
        names_skipped_duplicate=skipped_dup,
        names_restored=restored,
        names_soft_deleted=soft_deleted,
    )
