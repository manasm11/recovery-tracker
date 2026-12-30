from datetime import UTC, date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # "employee" or "admin"
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="employee")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # Calls this user should make per day (feature 7). None = no target set.
    daily_target: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, index=True
    )
    balance: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    monopoly_flag: Mapped[bool] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # Why it was soft-deleted: "manual", "sync_paid_up", "sync_not_in_marg". Only
    # "sync_*" deletions are undone automatically by the Marg sync.
    deleted_reason: Mapped[str | None] = mapped_column(String(30), nullable=True, default=None)

    # ---- Marg link (feature 2) ----
    marg_code: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    area: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    marg_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # ---- Overdue / aging from Marg open bills (feature 4) ----
    # None = use the app default (settings.default_credit_days).
    credit_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    overdue_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    oldest_due_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    aging_0_30: Mapped[float | None] = mapped_column(Float, nullable=True)
    aging_31_60: Mapped[float | None] = mapped_column(Float, nullable=True)
    aging_61_90: Mapped[float | None] = mapped_column(Float, nullable=True)
    aging_90_plus: Mapped[float | None] = mapped_column(Float, nullable=True)

    # ---- Receipts (feature 3) ----
    last_receipt_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_receipt_amount: Mapped[float | None] = mapped_column(Float, nullable=True)

    # ---- Assignment (feature 7) ----
    assigned_to: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )

    # ---- Hold orders (feature 9) ----
    on_hold: Mapped[bool] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    hold_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    hold_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hold_set_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    contacts: Mapped[list["Contact"]] = relationship(
        back_populates="customer",
        cascade="all, delete-orphan",
        order_by="Contact.id.asc()",
    )

    reminders: Mapped[list["Reminder"]] = relationship(
        back_populates="customer",
        cascade="all, delete-orphan",
        order_by="Reminder.reminder_date.desc()",
    )

    escalations: Mapped[list["Escalation"]] = relationship(
        cascade="all, delete-orphan",
        order_by="Escalation.raised_at.desc()",
        lazy="selectin",
    )
    disputes: Mapped[list["Dispute"]] = relationship(
        cascade="all, delete-orphan",
        order_by="Dispute.raised_at.desc()",
        lazy="selectin",
    )

    @property
    def escalation_open(self) -> bool:
        return any(e.status == "open" for e in self.escalations)

    @property
    def dispute_open(self) -> bool:
        return any(d.status == "open" for d in self.disputes)


class Contact(Base):
    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    customer: Mapped["Customer"] = relationship(back_populates="contacts")


class Reminder(Base):
    __tablename__ = "reminders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Date the reminder call was made.
    reminder_date: Mapped[date] = mapped_column(Date, nullable=False)
    # What the customer said during the call.
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Next date the customer promised / next follow-up date.
    next_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    # Quick answer button pressed (feature 5): see OUTCOMES.
    outcome: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # Amount the customer promised to pay on next_date (optional).
    promise_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Set by the Marg sync (feature 3): None/"pending", "kept", "broken".
    promise_status: Mapped[str | None] = mapped_column(String(10), nullable=True)
    promise_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    customer: Mapped["Customer"] = relationship(back_populates="reminders")


# Values for Reminder.outcome (feature 5).
OUTCOMES = (
    "payment_done",  # customer says payment already made
    "will_pay",  # promised to pay on next_date
    "not_picking",  # did not pick up / switched off
    "dispute",  # disputes the bill (rate, breakage/expiry)
    "send_ledger",  # asked for ledger / statement
    "wrong_number",
    "other",
)


class Escalation(Base):
    """Employee hands a customer to the owner (feature 1)."""

    __tablename__ = "escalations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    raised_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    raised_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # "open" (with the owner), "handled" (owner dealt with it), "returned" (sent back)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open", index=True)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class Dispute(Base):
    """Rate difference / pending breakage-expiry credit note etc. (feature 10)."""

    __tablename__ = "disputes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # "rate_difference", "breakage_expiry", "other"
    kind: Mapped[str] = mapped_column(String(30), nullable=False, default="other")
    amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    bill_no: Mapped[str | None] = mapped_column(String(40), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Who should sort it out: "owner" or "accounts"
    assigned_role: Mapped[str] = mapped_column(String(20), nullable=False, default="owner")
    raised_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    raised_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # "open", "resolved"
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open", index=True)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)


class OpenBill(Base):
    """An unpaid Marg bill (pendings). Replaced wholesale for a customer on each sync."""

    __tablename__ = "open_bills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bill_no: Mapped[str] = mapped_column(String(40), nullable=False)
    bill_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    # Still unpaid. Negative = unadjusted credit (on-account receipt, credit note).
    balance: Mapped[float] = mapped_column(Float, nullable=False, default=0)


class Receipt(Base):
    """A payment received, from Marg (book R)."""

    __tablename__ = "receipts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    receipt_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    voucher: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    narration: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Dedupe key from the sender, unique across the table.
    source_key: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Cheque(Base):
    """Post-dated cheque given by a customer (feature 8)."""

    __tablename__ = "cheques"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cheque_no: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    bank: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    cheque_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # "pending", "deposited", "cleared", "bounced", "cancelled"
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    status_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Alert(Base):
    """Something the owner/billing should see: held customer billed, cheque bounced..."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # "held_customer_billed", "cheque_bounced", "promise_broken", "sync"
    kind: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    seen_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # Dedupe key; NULL allowed for one-off alerts.
    source_key: Mapped[str | None] = mapped_column(String(120), nullable=True, unique=True)


class TimelineEvent(Base):
    """WhatsApp message / missed call / sale pushed from the shop PC (feature 11)."""

    __tablename__ = "timeline_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    # "whatsapp_in", "whatsapp_out", "missed_call", "sale"
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_key: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)


class SyncRun(Base):
    """One Marg sync push (feature 2)."""

    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    export_label: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    ok: Mapped[bool] = mapped_column(Integer, nullable=False, default=0)
    # JSON-encoded MargSyncResult
    stats: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
