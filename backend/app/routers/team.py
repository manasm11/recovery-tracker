"""Feature 7: areas, assignment, daily targets, team dashboard."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin
from app.models import Customer, Receipt, Reminder, User
from app.services import today_ist

router = APIRouter(prefix="/api/team", tags=["team"])


class AreaAssignee(BaseModel):
    user_id: int
    username: str
    count: int


class AreaRow(BaseModel):
    area: str | None
    customers: int
    balance: float
    overdue: float
    assigned: list[AreaAssignee]
    unassigned: int


class AssignRequest(BaseModel):
    user_id: int | None
    areas: list[str | None] | None = None
    customer_ids: list[int] | None = None
    only_unassigned: bool = False

    @model_validator(mode="after")
    def _need_target(self):
        if not self.areas and not self.customer_ids:
            raise ValueError("Give areas or customer_ids")
        return self


class AssignResult(BaseModel):
    updated: int


class TargetRequest(BaseModel):
    daily_target: int | None = Field(default=None, ge=0, le=500)


class TargetResult(BaseModel):
    id: int
    username: str
    daily_target: int | None


class PromiseTotals(BaseModel):
    count: int
    amount: float


class DashboardRow(BaseModel):
    user_id: int
    username: str
    role: str
    daily_target: int | None
    assigned_customers: int
    assigned_overdue: float
    calls_today: int
    calls_this_week: int
    calls_last_week: int
    promises_this_week: PromiseTotals
    promises_kept: int
    promises_broken: int
    collected_this_week: float
    collected_last_week: float


class MeOut(BaseModel):
    daily_target: int | None
    calls_today: int
    assigned_customers: int


def _active():
    return Customer.deleted_at.is_(None)


@router.get("/areas", response_model=list[AreaRow])
def areas(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> list[AreaRow]:
    users = {u.id: u.username for u in db.query(User).all()}
    rows: dict[str | None, dict] = {}
    for c in db.query(Customer).filter(_active()).all():
        key = c.area or None
        r = rows.setdefault(
            key, {"customers": 0, "balance": 0.0, "overdue": 0.0, "by": {}, "unassigned": 0}
        )
        r["customers"] += 1
        r["balance"] += c.balance or 0
        r["overdue"] += c.overdue_amount or 0
        if c.assigned_to is None:
            r["unassigned"] += 1
        else:
            r["by"][c.assigned_to] = r["by"].get(c.assigned_to, 0) + 1
    out = [
        AreaRow(
            area=k,
            customers=r["customers"],
            balance=r["balance"],
            overdue=r["overdue"],
            assigned=[
                AreaAssignee(user_id=uid, username=users.get(uid, "?"), count=n)
                for uid, n in sorted(r["by"].items())
            ],
            unassigned=r["unassigned"],
        )
        for k, r in rows.items()
    ]
    out.sort(key=lambda a: (-a.overdue, a.area or ""))
    return out


@router.post("/assign", response_model=AssignResult)
def assign(
    payload: AssignRequest, db: Session = Depends(get_db), _: User = Depends(require_admin)
) -> AssignResult:
    if payload.user_id is not None and db.get(User, payload.user_id) is None:
        raise HTTPException(status_code=404, detail="User not found")
    conds = []
    if payload.areas:
        named = [a for a in payload.areas if a]
        parts = []
        if named:
            parts.append(Customer.area.in_(named))
        if len(named) != len(payload.areas):
            parts.append(Customer.area.is_(None))
            parts.append(Customer.area == "")
        conds.append(or_(*parts))
    if payload.customer_ids:
        conds.append(Customer.id.in_(payload.customer_ids))
    query = db.query(Customer).filter(_active(), or_(*conds))
    if payload.only_unassigned:
        query = query.filter(Customer.assigned_to.is_(None))
    updated = 0
    for c in query.all():
        c.assigned_to = payload.user_id
        updated += 1
    db.commit()
    return AssignResult(updated=updated)


@router.patch("/users/{user_id}", response_model=TargetResult)
def set_target(
    user_id: int,
    payload: TargetRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    user.daily_target = payload.daily_target
    db.commit()
    db.refresh(user)
    return user


def _calls(db: Session, start, end) -> dict[int, int]:
    """Calls per user between two dates, both inclusive. Rows whose notes start with "["
    are system entries (cheque bounced, WhatsApp statement, owner notes), not calls."""
    rows = (
        db.query(Reminder.created_by, func.count(Reminder.id))
        .filter(
            Reminder.deleted_at.is_(None),
            Reminder.created_by.isnot(None),
            Reminder.reminder_date >= start,
            Reminder.reminder_date <= end,
            or_(Reminder.notes.is_(None), ~Reminder.notes.like("[%")),
        )
        .group_by(Reminder.created_by)
        .all()
    )
    return {uid: n for uid, n in rows}


def _collected(db: Session, start, end) -> dict[int, float]:
    rows = (
        db.query(Customer.assigned_to, func.coalesce(func.sum(Receipt.amount), 0.0))
        .join(Receipt, Receipt.customer_id == Customer.id)
        .filter(
            Customer.assigned_to.isnot(None),
            Receipt.receipt_date >= start,
            Receipt.receipt_date <= end,
        )
        .group_by(Customer.assigned_to)
        .all()
    )
    return {uid: float(s) for uid, s in rows}


@router.get("/dashboard", response_model=list[DashboardRow])
def dashboard(
    db: Session = Depends(get_db), _: User = Depends(require_admin)
) -> list[DashboardRow]:
    today = today_ist()
    monday = today - timedelta(days=today.weekday())
    last_monday = monday - timedelta(days=7)
    last_sunday = monday - timedelta(days=1)

    today_calls = _calls(db, today, today)
    week_calls = _calls(db, monday, today)
    last_calls = _calls(db, last_monday, last_sunday)
    got_week = _collected(db, monday, today)
    got_last = _collected(db, last_monday, last_sunday)

    assigned = {
        uid: (n, float(o))
        for uid, n, o in db.query(
            Customer.assigned_to,
            func.count(Customer.id),
            func.coalesce(func.sum(Customer.overdue_amount), 0.0),
        )
        .filter(_active(), Customer.assigned_to.isnot(None))
        .group_by(Customer.assigned_to)
        .all()
    }

    promises: dict[int, list[float]] = {}
    kept: dict[int, int] = {}
    broken: dict[int, int] = {}
    for r in db.query(Reminder).filter(
        Reminder.deleted_at.is_(None),
        Reminder.created_by.isnot(None),
        Reminder.reminder_date >= monday,
        Reminder.reminder_date <= today,
    ):
        if r.outcome == "will_pay":
            p = promises.setdefault(r.created_by, [0, 0.0])
            p[0] += 1
            p[1] += r.promise_amount or 0
        if r.promise_status == "kept":
            kept[r.created_by] = kept.get(r.created_by, 0) + 1
        elif r.promise_status == "broken":
            broken[r.created_by] = broken.get(r.created_by, 0) + 1

    out = []
    for u in db.query(User).order_by(User.username.asc()).all():
        n, overdue = assigned.get(u.id, (0, 0.0))
        pc, pa = promises.get(u.id, [0, 0.0])
        out.append(
            DashboardRow(
                user_id=u.id,
                username=u.username,
                role=u.role,
                daily_target=u.daily_target,
                assigned_customers=n,
                assigned_overdue=overdue,
                calls_today=today_calls.get(u.id, 0),
                calls_this_week=week_calls.get(u.id, 0),
                calls_last_week=last_calls.get(u.id, 0),
                promises_this_week=PromiseTotals(count=int(pc), amount=pa),
                promises_kept=kept.get(u.id, 0),
                promises_broken=broken.get(u.id, 0),
                collected_this_week=got_week.get(u.id, 0.0),
                collected_last_week=got_last.get(u.id, 0.0),
            )
        )
    return out


@router.get("/me", response_model=MeOut)
def me(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MeOut:
    today = today_ist()
    assigned = (
        db.query(func.count(Customer.id))
        .filter(_active(), Customer.assigned_to == user.id)
        .scalar()
    )
    return MeOut(
        daily_target=user.daily_target,
        calls_today=_calls(db, today, today).get(user.id, 0),
        assigned_customers=assigned or 0,
    )
