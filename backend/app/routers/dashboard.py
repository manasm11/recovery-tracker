from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import get_current_user
from app.marg_utils import format_inr
from app.models import Customer, Reminder, User
from app.schemas import CallDetail, CustomerStatus, DailyCount, DashboardStats, MyActivity, UserOut
from app.services import compute_status, has_open_dispute, has_open_escalation, today_ist

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _all_statuses(db: Session) -> list[CustomerStatus]:
    today = today_ist()
    customers = db.query(Customer).filter(Customer.deleted_at.is_(None)).all()
    return [compute_status(c, today) for c in customers]


def _resolve_target_user(
    db: Session, current_user: User, user_id: int | None
) -> int:
    """Return the effective user ID to query. Admins may specify another user."""
    if user_id is None:
        return current_user.id
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can view other users' activity")
    return user_id


class TodayItem(CustomerStatus):
    """A customer to call today, with why (feature 11)."""

    reason: str
    # 1 promise due, 2 promise broken in the last 14 days, 3 call date due, 4 overdue in Marg
    group: int
    promise_amount: float | None = None
    promise_date: date | None = None


BROKEN_RECENT_DAYS = 14
PROMISE_GRACE_DAYS = 2  # as in the sync: a promise is broken 2 days after its pay-by date


def _short_day(d: date) -> str:
    return f"{d.day} {d:%b}"


def _today_entry(c: Customer, today: date) -> tuple[int, str, Reminder | None] | None:
    """(group, reason, promise reminder) for one customer, or None to leave them off."""
    calls = sorted(
        (r for r in c.reminders if r.deleted_at is None),
        key=lambda r: (r.reminder_date, r.id),
        reverse=True,
    )
    latest = calls[0] if calls else None
    if latest is not None:
        if latest.reminder_date >= today:
            return None  # already called today
        if latest.next_date is not None and latest.next_date > today:
            return None  # a call is planned for later
    promise = next((r for r in calls if r.outcome == "will_pay"), None)

    groups: dict[int, str] = {}
    if promise is not None and promise.next_date is not None:
        status = promise.promise_status
        if status in (None, "pending") and promise.next_date <= today:
            amount = f"₹{format_inr(promise.promise_amount)} " if promise.promise_amount else ""
            groups[1] = f"Promised {amount}by {_short_day(promise.next_date)}"
        broken_on = promise.next_date + timedelta(days=PROMISE_GRACE_DAYS)
        if status == "broken" and broken_on >= today - timedelta(days=BROKEN_RECENT_DAYS):
            groups[2] = "Promise broken"
    if latest is not None and latest.next_date is not None:
        late = (today - latest.next_date).days
        if late == 0:
            groups[3] = "Call date today"
        else:
            groups[3] = f"Call date passed {late} day{'s' if late != 1 else ''}"
    elif c.overdue_amount is not None and c.overdue_amount > 0:
        reason = f"Overdue ₹{format_inr(c.overdue_amount)}"
        if c.oldest_due_days is not None:
            reason += f", oldest {c.oldest_due_days} days"
        groups[4] = reason

    if not groups:
        return None
    nothing_overdue = c.overdue_amount is not None and c.overdue_amount <= 0
    if nothing_overdue and 1 not in groups and 3 not in groups:
        return None  # all bills within credit days, and no promise or call date asks for a call
    group = min(groups)
    return group, groups[group], promise if group in (1, 2) else None


@router.get("/today", response_model=list[TodayItem])
def reminders_for_today(
    user_id: int | None = Query(default=None),
    limit: int = Query(default=60, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[TodayItem]:
    """Who to call today, in priority order (group, then overdue amount, then balance).

    Employees see customers assigned to them plus unassigned ones; admins see everyone, or
    one employee's list with ?user_id=.
    """
    today = today_ist()
    q = (
        select(Customer)
        .where(Customer.deleted_at.is_(None))
        .options(selectinload(Customer.reminders))
    )
    if user.role != "admin" or user_id is not None:
        target = user.id if user_id == user.id else _resolve_target_user(db, user, user_id)
        q = q.where(or_(Customer.assigned_to.is_(None), Customer.assigned_to == target))
    rows: list[tuple[tuple, TodayItem]] = []
    for c in db.scalars(q).all():
        if has_open_escalation(c) or has_open_dispute(c):
            continue
        entry = _today_entry(c, today)
        if entry is None:
            continue
        group, reason, promise = entry
        item = TodayItem(
            **compute_status(c, today).model_dump(),
            reason=reason,
            group=group,
            promise_amount=promise.promise_amount if promise else None,
            promise_date=promise.next_date if promise else None,
        )
        key = (group, -(c.overdue_amount or 0), -(c.balance or 0), c.name.lower(), c.id)
        rows.append((key, item))
    rows.sort(key=lambda t: t[0])
    return [item for _, item in rows[:limit]]


@router.get("/stats", response_model=DashboardStats)
def stats(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> DashboardStats:
    statuses = _all_statuses(db)
    return DashboardStats(
        total_customers=len(statuses),
        due_today=sum(1 for s in statuses if s.status == "due_today"),
        overdue=sum(1 for s in statuses if s.status == "overdue"),
        never_contacted=sum(1 for s in statuses if s.status == "never_contacted"),
        no_followup=sum(1 for s in statuses if s.status == "no_followup"),
    )


@router.get("/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[User]:
    """List all users. Admin only."""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    return db.query(User).order_by(User.username.asc()).all()


@router.get("/my-activity", response_model=MyActivity)
def my_activity(
    user_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MyActivity:
    """Return daily call counts for the last 30 days. Admins can pass user_id."""
    target_uid = _resolve_target_user(db, user, user_id)
    today = today_ist()
    since = today - timedelta(days=29)

    rows = (
        db.query(
            Reminder.reminder_date,
            func.count(Reminder.id),
        )
        .filter(
            Reminder.created_by == target_uid,
            Reminder.deleted_at.is_(None),
            Reminder.reminder_date >= since,
        )
        .group_by(Reminder.reminder_date)
        .order_by(Reminder.reminder_date.asc())
        .all()
    )

    counts_map = {r[0]: r[1] for r in rows}
    daily_counts = [
        DailyCount(date=since + timedelta(days=i), count=counts_map.get(since + timedelta(days=i), 0))
        for i in range(30)
    ]

    return MyActivity(
        calls_today=counts_map.get(today, 0),
        daily_counts=daily_counts,
    )


@router.get("/calls-on-date", response_model=list[CallDetail])
def calls_on_date(
    target_date: date,
    user_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[CallDetail]:
    """Return customers called on a specific date. Admins can pass user_id."""
    target_uid = _resolve_target_user(db, user, user_id)
    rows = (
        db.query(Reminder, Customer.name)
        .join(Customer, Reminder.customer_id == Customer.id)
        .filter(
            Reminder.created_by == target_uid,
            Reminder.deleted_at.is_(None),
            Reminder.reminder_date == target_date,
        )
        .order_by(Reminder.id.asc())
        .all()
    )
    return [
        CallDetail(
            customer_id=r.customer_id,
            customer_name=name,
            notes=r.notes,
            reminder_date=r.reminder_date,
        )
        for r, name in rows
    ]
