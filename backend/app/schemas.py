from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


# ---- Auth ----
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str


# ---- Reminders ----
class ReminderBase(BaseModel):
    reminder_date: date
    notes: str = ""
    next_date: date | None = None


class ReminderCreate(BaseModel):
    reminder_date: date | None = None
    notes: str = ""
    next_date: date | None = None
    # Quick answer button (see models.OUTCOMES); None = old free-text behaviour.
    outcome: str | None = None
    promise_amount: float | None = None


class ReminderOut(ReminderBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    created_at: datetime
    deleted_at: datetime | None = None
    created_by: int | None = None
    outcome: str | None = None
    promise_amount: float | None = None
    promise_status: str | None = None


# ---- Customers ----
class CustomerBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str = Field(default="", max_length=40)


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    balance: float | None = None


class CustomerOut(CustomerBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    deleted_at: datetime | None = None
    balance: float | None = None
    monopoly_flag: bool = False

    # v2 fields (see models.Customer)
    marg_code: str | None = None
    area: str | None = None
    marg_synced_at: datetime | None = None
    credit_days: int | None = None
    overdue_amount: float | None = None
    oldest_due_days: int | None = None
    aging_0_30: float | None = None
    aging_31_60: float | None = None
    aging_61_90: float | None = None
    aging_90_plus: float | None = None
    last_receipt_date: date | None = None
    last_receipt_amount: float | None = None
    assigned_to: int | None = None
    on_hold: bool = False
    hold_reason: str | None = None
    hold_set_at: datetime | None = None
    # True when the customer has an open escalation / open dispute.
    escalation_open: bool = False
    dispute_open: bool = False


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    contact_name: str
    phone: str
    created_at: datetime
    deleted_at: datetime | None = None


class ContactCreate(BaseModel):
    contact_name: str = Field(default="", max_length=200)
    phone: str = Field(min_length=1, max_length=40)


class ContactUpdate(BaseModel):
    contact_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, min_length=1, max_length=40)


class CustomerWithReminders(CustomerOut):
    contacts: list[ContactOut] = []
    reminders: list[ReminderOut] = []


class CustomerStatus(CustomerOut):
    """Customer plus a summary of their reminder status (for dashboards / lists)."""

    last_reminder_date: date | None = None
    next_date: date | None = None
    last_notes: str | None = None
    reminders_count: int = 0
    # "due_today", "overdue", "upcoming", "no_followup", "never_contacted"
    status: str


class PaginatedCustomers(BaseModel):
    items: list["CustomerStatus"]
    total: int


class DeletedCustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone: str
    created_at: datetime
    deleted_at: datetime
    balance: float | None = None
    days_until_purge: int = 0


# ---- Dashboard ----
class DashboardStats(BaseModel):
    total_customers: int
    due_today: int
    overdue: int
    never_contacted: int
    no_followup: int


class DailyCount(BaseModel):
    date: date
    count: int


class MyActivity(BaseModel):
    calls_today: int
    daily_counts: list[DailyCount]


class CallDetail(BaseModel):
    customer_id: int
    customer_name: str
    notes: str
    reminder_date: date


# ---- Import ----
class ImportRequest(BaseModel):
    text: str = Field(min_length=1)


class ImportedCustomerInfo(BaseModel):
    name: str
    amount: float


class ImportResult(BaseModel):
    imported: int
    duplicates: int
    credit_skipped: int
    total_parsed: int
    restored: int = 0
    soft_deleted: int = 0
    names_imported: list[ImportedCustomerInfo]
    names_skipped_credit: list[ImportedCustomerInfo]
    names_restored: list[ImportedCustomerInfo] = []
    names_soft_deleted: list[ImportedCustomerInfo] = []
    names_skipped_duplicate: list[ImportedCustomerInfo]
