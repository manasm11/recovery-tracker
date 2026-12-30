"""Contract for the Marg sync push from the shop PC (features 2, 3, 4, 9, 11).

The PC script (private ddg-docs repo, scripts/recovery-sync/push.py) builds a
MargSyncPayload from the newest Marg export and POSTs it as JSON to
POST /api/sync/marg with header ``X-Sync-Token: <settings.sync_token>``.

Matching a party to a customer, in order:
  1. ``links`` (explicit customer_id -> code, used once for hand matches)
  2. Customer.marg_code == party.code
  3. normalised name: re.sub(r"[^A-Z0-9]", "", s.upper()) of
     f"{party.name} {party.station}" equals that of Customer.name, among
     customers with no marg_code (active ones first, then soft-deleted ones,
     which are restored)
  4. otherwise a new customer named f"{party.name} {party.station}".strip()

Phones are 10-digit Indian mobile numbers, already filtered on the PC.
Dates are local (Asia/Kolkata) dates; datetimes are timezone-aware.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class SyncParty(BaseModel):
    code: str = Field(min_length=1, max_length=20)  # Marg party code, e.g. "X001"
    name: str  # Marg name without the station, e.g. "EXAMPLE MEDICAL HALL"
    station: str = ""  # Marg station/area, e.g. "SAMPLE NAGAR"
    phones: list[str] = []
    balance: float  # amount the customer owes (positive)
    credit_days: int | None = None  # None = keep the customer's/app default


class SyncOpenBill(BaseModel):
    code: str
    bill_no: str
    bill_date: date
    amount: float
    balance: float  # unpaid part; negative = unadjusted credit


class SyncReceipt(BaseModel):
    code: str
    receipt_date: date
    amount: float
    voucher: str = ""
    narration: str = ""
    source_key: str  # unique per receipt, stable across pushes


class SyncSale(BaseModel):
    """Recent sales bills (last ~10 days), used to alert on held customers."""

    code: str
    bill_no: str
    bill_date: date
    amount: float


class SyncEvent(BaseModel):
    """WhatsApp message or missed call, matched to customers by phone."""

    phone: str  # 10 digits
    ts: datetime
    kind: Literal["whatsapp_in", "whatsapp_out", "missed_call"]
    summary: str = ""  # message text (trimmed to ~300 chars) or "Missed call"
    source_key: str


class SyncLink(BaseModel):
    customer_id: int
    code: str


class MargSyncPayload(BaseModel):
    export_label: str  # e.g. "2026-12-27"
    as_of: date  # last date covered by the export
    # full=True: `parties` is the COMPLETE list of debtors with balance >= 1.
    # Linked customers missing from it (or with balance < 1) are soft-deleted
    # with deleted_reason "sync_paid_up", unless they have an open escalation,
    # an open dispute, a hold or a pending promise. One push never soft-deletes
    # more than max(20, half of the linked customers); a bigger one deletes
    # nothing and returns a warning. full=False: only upsert what is given
    # (events-only pushes).
    full: bool = True
    parties: list[SyncParty] = []
    open_bills: list[SyncOpenBill] = []  # every open bill of every party sent
    receipts: list[SyncReceipt] = []
    sales: list[SyncSale] = []
    events: list[SyncEvent] = []
    links: list[SyncLink] = []


class MargSyncResult(BaseModel):
    sync_run_id: int
    updated: int = 0
    created: int = 0
    restored: int = 0
    soft_deleted: int = 0
    phones_added: int = 0
    open_bills: int = 0
    receipts_added: int = 0
    events_added: int = 0
    alerts_added: int = 0
    promises_kept: int = 0
    promises_broken: int = 0
    warnings: list[str] = []
