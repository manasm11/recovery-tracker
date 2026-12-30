"""Marg sync: the nightly push from the shop PC (features 2, 3, 4, 9, 11).

POST /api/sync/marg takes a MargSyncPayload (app/sync_schemas.py, which also gives the
matching order) and applies it in one transaction, in phases:

  parties -> open bills and aging -> receipts -> promises -> sales -> events -> soft-delete

Every push leaves one SyncRun row: ok with the MargSyncResult as JSON, or failed with the
error (the data changes are rolled back). Lookups are dicts built once per push; the only
queries are a fixed number per phase (IN lists chunked by 500).
"""

import hmac
import json
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, require_admin
from app.marg_utils import (
    IST,
    as_utc,
    chunked,
    fit_key,
    format_day,
    format_inr,
    ist_date,
    ist_midnight,
    normalise_name,
    phone10,
    phone_keys,
)
from app.models import (
    Alert,
    Contact,
    Customer,
    OpenBill,
    Receipt,
    Reminder,
    SyncRun,
    TimelineEvent,
    User,
)
from app.sync_schemas import MargSyncPayload, MargSyncResult, SyncOpenBill, SyncParty

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sync", tags=["sync"])

PAID_UP_BELOW = 1.0  # a balance under this counts as paid up
PROMISE_GRACE_DAYS = 2  # a payment up to 2 days after the promised date still counts
MAX_WARNINGS = 200
# The soft-delete phase stops (and deletes nothing) if it would remove more than
# max(SAFETY_MIN, SAFETY_SHARE x active linked customers): a broken export, not a busy day.
SAFETY_MIN = 20
SAFETY_SHARE = 0.5


def require_sync_token(x_sync_token: str | None = Header(default=None)) -> None:
    expected = get_settings().sync_token
    if not expected:
        raise HTTPException(status_code=503, detail="Marg sync is not configured")
    if not x_sync_token or not hmac.compare_digest(
        x_sync_token.encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="Bad sync token")


# ---------------------------------------------------------------- context
@dataclass
class _Ctx:
    db: Session
    payload: MargSyncPayload
    now: datetime
    default_credit_days: int
    result: MargSyncResult
    customers: list[Customer]
    # party code -> customer updated or created from that party in this push
    synced: dict[str, Customer] = field(default_factory=dict)
    party_by_code: dict[str, SyncParty] = field(default_factory=dict)
    # code -> customer for bills/receipts/sales (synced + other linked customers)
    code_map: dict[str, Customer] = field(default_factory=dict)
    # codes whose data is ignored (matched a customer deleted by hand)
    skipped_codes: set[str] = field(default_factory=set)
    dropped_warnings: int = 0

    def warn(self, message: str) -> None:
        if len(self.result.warnings) < MAX_WARNINGS:
            self.result.warnings.append(message)
        else:
            self.dropped_warnings += 1


def _restorable(c: Customer) -> bool:
    """Soft-deleted by a sync or the old one-off update (NULL), not by a person."""
    return c.deleted_reason is None or c.deleted_reason.startswith("sync_")


def _rank(c: Customer) -> int:
    if c.deleted_at is None:
        return 0
    return 1 if _restorable(c) else 2


def _pick(cands: list[Customer]) -> Customer:
    return min(cands, key=lambda c: (_rank(c), c.id))


def _is_pending_promise(r: Reminder) -> bool:
    return (
        r.deleted_at is None
        and r.outcome == "will_pay"
        and r.promise_status in (None, "pending")
    )


# ---------------------------------------------------------------- phase 1: parties
def _apply_links(ctx: _Ctx) -> None:
    """Hand matches: give the code to the linked customer and take it from any other."""
    by_id = {c.id: c for c in ctx.customers}
    seen_codes: set[str] = set()
    seen_ids: set[int] = set()
    for link in ctx.payload.links:
        cust = by_id.get(link.customer_id)
        if cust is None:
            ctx.warn(f"Link {link.code} -> customer {link.customer_id} ignored: no such customer")
            continue
        if cust.deleted_at is not None and not _restorable(cust):
            ctx.warn(f"Link {link.code} -> customer {cust.id} ignored: deleted by hand")
            continue
        if link.code in seen_codes or cust.id in seen_ids:
            ctx.warn(f"Link {link.code} -> customer {cust.id} ignored: already linked in this push")
            continue
        seen_codes.add(link.code)
        seen_ids.add(cust.id)
        for other in ctx.customers:
            if other is not cust and other.marg_code == link.code:
                other.marg_code = None
                ctx.warn(f"Code {link.code} moved from customer {other.id} to customer {cust.id}")
        cust.marg_code = link.code


def _new_name(party: SyncParty) -> str:
    return " ".join(f"{party.name} {party.station}".split())[:200]


def _add_phones(ctx: _Ctx, cust: Customer, phones: list[str]) -> None:
    """Add Marg phones the customer doesn't have. Numbers staff deleted stay deleted."""
    have = phone_keys(cust.phone)
    removed: set[str] = set()
    for ct in cust.contacts:
        if ct.deleted_at is None:
            have |= phone_keys(ct.phone)
        else:
            removed |= phone_keys(ct.phone)
    for raw in phones:
        k = phone10(raw)
        if not k or k in have or k in removed:
            continue
        if not (cust.phone or "").strip():
            cust.phone = k
        else:
            cust.contacts.append(Contact(contact_name="Marg", phone=k))
        have.add(k)
        ctx.result.phones_added += 1


def _apply_party(ctx: _Ctx, cust: Customer, party: SyncParty) -> None:
    cust.marg_code = party.code
    station = party.station.strip()
    if station:
        cust.area = station[:100]
    cust.balance = round(party.balance, 2)
    if party.credit_days is not None:
        cust.credit_days = party.credit_days
    elif cust.credit_days is None:
        cust.credit_days = ctx.default_credit_days
    cust.marg_synced_at = ctx.now
    _add_phones(ctx, cust, party.phones)


def _match(ctx, party, by_code, by_norm, claimed) -> Customer | None:
    code = party.code
    cands = [c for c in by_code.get(code, []) if c.id not in claimed]
    if cands:
        cust = _pick(cands)
        if len(cands) > 1:
            ids = ", ".join(str(c.id) for c in cands)
            ctx.warn(f"Code {code} is on customers {ids}; updated customer {cust.id}")
        return cust
    norm = normalise_name(f"{party.name} {party.station}")
    if not norm:
        return None
    cands = [c for c in by_norm.get(norm, []) if c.marg_code is None and c.id not in claimed]
    if not cands:
        return None
    cust = _pick(cands)
    if len(cands) > 1:
        ids = ", ".join(str(c.id) for c in cands)
        ctx.warn(f"Party {code} matches customers {ids} by name; used customer {cust.id}")
    return cust


def _party_phase(ctx: _Ctx) -> None:
    _apply_links(ctx)
    by_code: dict[str, list[Customer]] = defaultdict(list)
    by_norm: dict[str, list[Customer]] = defaultdict(list)
    for c in ctx.customers:
        if c.marg_code:
            by_code[c.marg_code].append(c)
        by_norm[normalise_name(c.name)].append(c)

    claimed: set[int] = set()
    res = ctx.result
    for party in ctx.payload.parties:
        code = party.code
        if code in ctx.party_by_code:
            ctx.warn(f"Party {code} sent twice; the second copy was ignored")
            continue
        ctx.party_by_code[code] = party

        cust = _match(ctx, party, by_code, by_norm, claimed)
        if cust is None:
            if party.balance < PAID_UP_BELOW:
                continue  # nothing owed: don't create
            cust = Customer(
                name=_new_name(party),
                phone="",
                created_at=ctx.now,
                # empty collections, so later phases never lazy-load them one by one
                contacts=[],
                reminders=[],
                escalations=[],
                disputes=[],
            )
            ctx.db.add(cust)
            ctx.customers.append(cust)
            res.created += 1
        else:
            claimed.add(cust.id)
            if cust.deleted_at is not None:
                if not _restorable(cust):
                    ctx.skipped_codes.add(code)
                    ctx.warn(
                        f"Party {code} matches customer {cust.id} ({cust.name}), deleted by hand;"
                        " not restored, its Marg data was skipped"
                    )
                    continue
                if party.balance < PAID_UP_BELOW:
                    continue  # paid up: stays deleted
                cust.deleted_at = None
                cust.deleted_reason = None
                res.restored += 1
            res.updated += 1
        _apply_party(ctx, cust, party)
        ctx.synced[code] = cust


def _build_code_map(ctx: _Ctx) -> dict[str, Customer]:
    """Codes of this push plus every other linked customer not deleted by hand."""
    groups: dict[str, list[Customer]] = defaultdict(list)
    for c in ctx.customers:
        if c.marg_code and _rank(c) < 2:
            groups[c.marg_code].append(c)
    code_map = {code: _pick(cs) for code, cs in groups.items()}
    code_map.update(ctx.synced)
    for code in ctx.skipped_codes:
        code_map.pop(code, None)
    return code_map


# ---------------------------------------------------------------- phase 2: open bills
def _set_aging(cust: Customer, bills: list[SyncOpenBill], ctx: _Ctx) -> None:
    as_of = ctx.payload.as_of
    credit = cust.credit_days if cust.credit_days is not None else ctx.default_credit_days
    buckets = [0.0, 0.0, 0.0, 0.0]
    overdue = 0.0
    credits = 0.0
    oldest: int | None = None
    for b in bills:
        if b.balance < 0:
            credits += b.balance
            continue
        if b.balance == 0:
            continue
        age = (as_of - b.bill_date).days
        buckets[0 if age <= 30 else 1 if age <= 60 else 2 if age <= 90 else 3] += b.balance
        if age > credit:
            overdue += b.balance
            oldest = age if oldest is None else max(oldest, age)
    cust.aging_0_30, cust.aging_31_60, cust.aging_61_90, cust.aging_90_plus = (
        round(x, 2) for x in buckets
    )
    cust.overdue_amount = round(max(0.0, overdue + credits), 2)
    cust.oldest_due_days = oldest


def _bills_phase(ctx: _Ctx) -> None:
    by_code: dict[str, list[SyncOpenBill]] = defaultdict(list)
    for b in ctx.payload.open_bills:
        by_code[b.code].append(b)
    if ctx.payload.full:
        targets = dict(ctx.synced)
    else:
        targets = {code: ctx.code_map[code] for code in by_code if code in ctx.code_map}
    unknown = sum(
        len(bills)
        for code, bills in by_code.items()
        if code not in targets and code not in ctx.skipped_codes
    )
    if unknown:
        ctx.warn(f"{unknown} open bill(s) of parties not matched to a customer were skipped")

    ids = sorted({c.id for c in targets.values()})
    for chunk in chunked(ids):
        ctx.db.execute(
            delete(OpenBill)
            .where(OpenBill.customer_id.in_(chunk))
            .execution_options(synchronize_session=False)
        )
    rows = []
    for code, cust in targets.items():
        bills = by_code.get(code, [])
        _set_aging(cust, bills, ctx)
        rows.extend(
            {
                "customer_id": cust.id,
                "bill_no": b.bill_no[:40],
                "bill_date": b.bill_date,
                "amount": round(b.amount, 2),
                "balance": round(b.balance, 2),
            }
            for b in bills
        )
    if rows:
        ctx.db.execute(insert(OpenBill), rows)
    ctx.result.open_bills = len(rows)


# ---------------------------------------------------------------- phase 3: receipts
def _existing_keys(db: Session, column, keys: list[str]) -> set[str]:
    found: set[str] = set()
    for chunk in chunked(sorted(set(keys))):
        found.update(db.scalars(select(column).where(column.in_(chunk))))
    return found


def _receipts_phase(ctx: _Ctx) -> None:
    db = ctx.db
    wanted = []
    seen: set[str] = set()
    unmatched = 0
    for r in ctx.payload.receipts:
        cust = ctx.code_map.get(r.code)
        if cust is None:
            if r.code not in ctx.skipped_codes:
                unmatched += 1
            continue
        key = fit_key(r.source_key)
        if key in seen:
            continue
        seen.add(key)
        wanted.append((cust, key, r))
    if unmatched:
        ctx.warn(f"{unmatched} receipt(s) of parties not matched to a customer were skipped")
    if not wanted:
        return

    existing = _existing_keys(db, Receipt.source_key, [k for _, k, _ in wanted])
    rows = [
        {
            "customer_id": cust.id,
            "receipt_date": r.receipt_date,
            "amount": round(r.amount, 2),
            "voucher": r.voucher[:40],
            "narration": r.narration,
            "source_key": key,
            "created_at": ctx.now,
        }
        for cust, key, r in wanted
        if key not in existing
    ]
    if rows:
        db.execute(insert(Receipt), rows)
    ctx.result.receipts_added = len(rows)

    # Newest receipt (date, then latest stored) of each customer with receipts in the payload.
    affected = {cust.id: cust for cust, _, _ in wanted}
    since = min(r.receipt_date for _, _, r in wanted)
    best: dict[int, tuple] = {}
    for chunk in chunked(sorted(affected)):
        q = select(Receipt.customer_id, Receipt.receipt_date, Receipt.id, Receipt.amount).where(
            Receipt.customer_id.in_(chunk), Receipt.receipt_date >= since
        )
        for cid, d, rid, amount in db.execute(q):
            if cid not in best or (d, rid) > best[cid][:2]:
                best[cid] = (d, rid, amount)
    for cid, (d, _, amount) in best.items():
        affected[cid].last_receipt_date = d
        affected[cid].last_receipt_amount = amount


# ---------------------------------------------------------------- alerts / events helpers
def _add_alerts(ctx: _Ctx, alerts: list[Alert]) -> None:
    if not alerts:
        return
    existing = _existing_keys(ctx.db, Alert.source_key, [a.source_key for a in alerts])
    for a in alerts:
        if a.source_key in existing:
            continue
        existing.add(a.source_key)
        a.created_at = ctx.now
        ctx.db.add(a)
        ctx.result.alerts_added += 1


def _insert_events(ctx: _Ctx, rows: list[dict]) -> None:
    if not rows:
        return
    existing = _existing_keys(ctx.db, TimelineEvent.source_key, [r["source_key"] for r in rows])
    new = [r for r in rows if r["source_key"] not in existing]
    if new:
        ctx.db.execute(insert(TimelineEvent), new)
    ctx.result.events_added += len(new)


# ---------------------------------------------------------------- phase 4: promises
def _promise_phase(ctx: _Ctx) -> None:
    promises = [
        (c, r)
        for c in ctx.customers
        if c.deleted_at is None
        for r in c.reminders
        if _is_pending_promise(r)
    ]
    if not promises:
        return
    since = min(r.reminder_date for _, r in promises)
    paid_on: dict[int, list] = defaultdict(list)
    for chunk in chunked(sorted({c.id for c, _ in promises})):
        q = select(Receipt.customer_id, Receipt.receipt_date).where(
            Receipt.customer_id.in_(chunk), Receipt.receipt_date >= since
        )
        for cid, d in ctx.db.execute(q):
            paid_on[cid].append(d)

    as_of = ctx.payload.as_of
    alerts = []
    for c, r in promises:
        end = r.next_date + timedelta(days=PROMISE_GRACE_DAYS) if r.next_date else None
        paid = any(r.reminder_date <= d and (end is None or d <= end) for d in paid_on[c.id])
        r.promise_checked_at = ctx.now
        if paid:
            r.promise_status = "kept"
            ctx.result.promises_kept += 1
        elif ctx.payload.full and end is not None and as_of > end and c.marg_code:
            # Only linked customers: an unlinked customer's payments never reach us.
            r.promise_status = "broken"
            ctx.result.promises_broken += 1
            what = f"₹{format_inr(r.promise_amount)}" if r.promise_amount else "payment"
            alerts.append(
                Alert(
                    kind="promise_broken",
                    customer_id=c.id,
                    message=(
                        f"{c.name}: promised {what} by {format_day(r.next_date)};"
                        " no payment in Marg"
                    ),
                    source_key=f"promise:{r.id}",
                )
            )
    _add_alerts(ctx, alerts)


# ---------------------------------------------------------------- phase 5: sales
def _sales_phase(ctx: _Ctx) -> None:
    rows = []
    alerts = []
    seen: set[str] = set()
    unmatched = 0
    for s in ctx.payload.sales:
        cust = ctx.code_map.get(s.code)
        if cust is None:
            if s.code not in ctx.skipped_codes:
                unmatched += 1
            continue
        key = fit_key(f"sale:{s.code}:{s.bill_no}")
        if key in seen:
            continue
        seen.add(key)
        rows.append(
            {
                "customer_id": cust.id,
                "ts": ist_midnight(s.bill_date),
                "kind": "sale",
                "summary": f"Bill {s.bill_no} · ₹{format_inr(s.amount)}",
                "source_key": key,
            }
        )
        if cust.on_hold and (
            cust.hold_set_at is None or s.bill_date >= ist_date(cust.hold_set_at)
        ):
            alerts.append(
                Alert(
                    kind="held_customer_billed",
                    customer_id=cust.id,
                    message=(
                        f"{cust.name} is on hold but was billed: bill {s.bill_no} on"
                        f" {format_day(s.bill_date)}, ₹{format_inr(s.amount)}"
                    ),
                    source_key=fit_key(f"hold:{s.code}:{s.bill_no}"),
                )
            )
    if unmatched:
        ctx.warn(f"{unmatched} sale(s) of parties not matched to a customer were skipped")
    _insert_events(ctx, rows)
    _add_alerts(ctx, alerts)


# ---------------------------------------------------------------- phase 6: events
def _phone_index(customers: list[Customer]) -> dict[str, set[int]]:
    index: dict[str, set[int]] = defaultdict(set)
    for c in customers:
        if c.deleted_at is not None:
            continue
        for k in phone_keys(c.phone):
            index[k].add(c.id)
        for ct in c.contacts:
            if ct.deleted_at is None:
                for k in phone_keys(ct.phone):
                    index[k].add(c.id)
    return index


def _events_phase(ctx: _Ctx) -> None:
    if not ctx.payload.events:
        return
    index = _phone_index(ctx.customers)
    wanted = []  # (base key, customer id, event)
    unmatched = 0
    for e in ctx.payload.events:
        k = phone10(e.phone)
        cids = sorted(index.get(k, ())) if k else []
        if not cids:
            unmatched += 1
            continue
        base = fit_key(e.source_key)
        wanted.extend((base, cid, e) for cid in cids)
    if unmatched:
        ctx.warn(f"{unmatched} event(s) did not match any customer's phone; not stored")
    if not wanted:
        return

    # One number on several customers: the first gets the sender's key, the others
    # "<key>@<customer id>". Dedupe on (key, customer) so either form counts as present.
    base_of: dict[str, str] = {}
    for base, cid, _ in wanted:
        base_of[base] = base
        base_of[fit_key(f"{base}@{cid}")] = base
    taken: set[str] = set()
    present: set[tuple[str, int]] = set()
    for chunk in chunked(sorted(base_of)):
        q = select(TimelineEvent.source_key, TimelineEvent.customer_id).where(
            TimelineEvent.source_key.in_(chunk)
        )
        for key, cid in ctx.db.execute(q):
            taken.add(key)
            present.add((base_of[key], cid))

    rows = []
    for base, cid, e in wanted:
        if (base, cid) in present:
            continue
        key = base if base not in taken else fit_key(f"{base}@{cid}")
        if key in taken:
            continue
        taken.add(key)
        present.add((base, cid))
        ts = e.ts if e.ts.tzinfo is not None else e.ts.replace(tzinfo=IST)
        rows.append(
            {
                "customer_id": cid,
                "ts": as_utc(ts),
                "kind": e.kind,
                "summary": e.summary[:1000],
                "source_key": key,
            }
        )
    if rows:
        ctx.db.execute(insert(TimelineEvent), rows)
    ctx.result.events_added += len(rows)


# ---------------------------------------------------------------- phase 7: soft-delete
def _protection(c: Customer) -> str | None:
    if any(e.status == "open" for e in c.escalations):
        return "open escalation"
    if any(d.status == "open" for d in c.disputes):
        return "open dispute"
    if c.on_hold:
        return "on hold"
    if any(_is_pending_promise(r) for r in c.reminders):
        return "promise pending"
    return None


def _soft_delete_phase(ctx: _Ctx) -> None:
    """Full sync: linked customers missing from Marg or paid up are soft-deleted."""
    if not ctx.payload.full:
        return
    to_delete = []
    linked = 0
    for c in ctx.customers:
        if c.deleted_at is not None or not c.marg_code:
            continue
        linked += 1
        party = ctx.party_by_code.get(c.marg_code)
        if party is None:
            reason = "sync_not_in_marg"
        elif ctx.synced.get(c.marg_code) is c and party.balance < PAID_UP_BELOW:
            reason = "sync_paid_up"
        else:
            continue
        why = _protection(c)
        if why:
            ctx.warn(f"Kept {c.name} ({c.marg_code}): {why}")
            continue
        to_delete.append((c, reason))

    limit = max(SAFETY_MIN, int(linked * SAFETY_SHARE))
    if len(to_delete) > limit:
        ctx.warn(
            f"Safety stop: this push would soft-delete {len(to_delete)} of {linked} linked"
            " customers, so nothing was soft-deleted. Check the export."
        )
        return
    for c, reason in to_delete:
        c.deleted_at = ctx.now
        c.deleted_reason = reason
        ctx.result.soft_deleted += 1


# ---------------------------------------------------------------- endpoint
def _run_sync(db: Session, payload: MargSyncPayload, now: datetime) -> MargSyncResult:
    customers = list(
        db.scalars(
            select(Customer).options(
                selectinload(Customer.contacts), selectinload(Customer.reminders)
            )
        )
    )
    ctx = _Ctx(
        db=db,
        payload=payload,
        now=now,
        default_credit_days=get_settings().default_credit_days,
        result=MargSyncResult(sync_run_id=0),
        customers=customers,
    )
    _party_phase(ctx)
    db.flush()  # ids for new customers
    ctx.code_map = _build_code_map(ctx)
    _bills_phase(ctx)
    _receipts_phase(ctx)
    _promise_phase(ctx)
    _sales_phase(ctx)
    _events_phase(ctx)
    _soft_delete_phase(ctx)
    if ctx.dropped_warnings:
        ctx.result.warnings.append(f"... and {ctx.dropped_warnings} more warning(s)")
    db.flush()
    return ctx.result


@router.post("/marg", response_model=MargSyncResult, dependencies=[Depends(require_sync_token)])
def sync_marg(payload: MargSyncPayload, db: Session = Depends(get_db)) -> MargSyncResult:
    started = datetime.now(UTC)
    label = payload.export_label[:40]
    try:
        result = _run_sync(db, payload, started)
        run = SyncRun(started_at=started, export_label=label, ok=1, stats="")
        db.add(run)
        db.flush()
        result.sync_run_id = run.id
        run.stats = result.model_dump_json()
        run.finished_at = datetime.now(UTC)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Marg sync failed")
        db.add(
            SyncRun(
                started_at=started,
                finished_at=datetime.now(UTC),
                export_label=label,
                ok=0,
                stats="",
                error=f"{type(exc).__name__}: {exc}"[:2000],
            )
        )
        db.commit()
        raise HTTPException(
            status_code=500, detail="Marg sync failed; nothing was changed"
        ) from exc
    return result


class SyncStatusOut(BaseModel):
    finished_at: datetime
    export_label: str


class SyncRunOut(BaseModel):
    id: int
    started_at: datetime
    finished_at: datetime | None
    export_label: str
    ok: bool
    stats: dict | None
    error: str | None


@router.get("/status", response_model=SyncStatusOut | None)
def sync_status(
    db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> SyncStatusOut | None:
    """When Marg data last arrived (any logged-in user); null before the first push."""
    run = db.scalars(
        select(SyncRun)
        .where(SyncRun.ok == 1)
        .order_by(SyncRun.finished_at.desc(), SyncRun.id.desc())
        .limit(1)
    ).first()
    if run is None:
        return None
    return SyncStatusOut(finished_at=as_utc(run.finished_at), export_label=run.export_label)


@router.get("/runs", response_model=list[SyncRunOut])
def sync_runs(
    db: Session = Depends(get_db), _: User = Depends(require_admin)
) -> list[SyncRunOut]:
    """The last 20 pushes, newest first (admin)."""
    out = []
    for run in db.scalars(select(SyncRun).order_by(SyncRun.id.desc()).limit(20)):
        try:
            stats = json.loads(run.stats) if run.stats else None
        except ValueError:
            stats = None
        out.append(
            SyncRunOut(
                id=run.id,
                started_at=as_utc(run.started_at),
                finished_at=as_utc(run.finished_at),
                export_label=run.export_label,
                ok=bool(run.ok),
                stats=stats,
                error=run.error,
            )
        )
    return out
