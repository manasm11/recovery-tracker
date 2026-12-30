"""Open bills, receipts, timeline and promises endpoints. Made-up data only."""

from datetime import UTC, datetime, timedelta

from app.models import (
    Customer,
    Dispute,
    Escalation,
    OpenBill,
    Receipt,
    Reminder,
    TimelineEvent,
    User,
)
from app.services import today_ist

T = today_ist()


def add_customer(db, name="Test Medical Store", **fields):
    c = Customer(name=name, phone=fields.pop("phone", "9000000001"), **fields)
    db.add(c)
    db.commit()
    return c.id


def uid(db, username="employee"):
    return db.query(User).filter(User.username == username).one().id


def add_reminder(db, cid, days_ago, next_in=None, **fields):
    r = Reminder(
        customer_id=cid,
        reminder_date=T - timedelta(days=days_ago),
        next_date=None if next_in is None else T + timedelta(days=next_in),
        notes=fields.pop("notes", "test note"),
        created_by=fields.pop("created_by", uid(db)),
        **fields,
    )
    db.add(r)
    db.commit()
    return r.id


def add_receipt(db, cid, days_ago, amount, key):
    db.add(Receipt(customer_id=cid, receipt_date=T - timedelta(days=days_ago), amount=amount,
                   voucher="R-1", narration="test", source_key=key))
    db.commit()


# ---------------------------------------------------------------- open bills
def test_open_bills_oldest_first_with_age(employee, db):
    cid = add_customer(db, credit_days=30)
    db.add_all([
        OpenBill(customer_id=cid, bill_no="B2", bill_date=T - timedelta(days=10),
                 amount=100, balance=100),
        OpenBill(customer_id=cid, bill_no="B1", bill_date=T - timedelta(days=50),
                 amount=300, balance=200),
    ])
    db.commit()
    r = employee.get(f"/api/customers/{cid}/open-bills")
    assert r.status_code == 200
    rows = r.json()
    assert [b["bill_no"] for b in rows] == ["B1", "B2"]
    assert rows[0]["age_days"] == 50 and rows[0]["balance"] == 200 and rows[0]["overdue"] is True
    assert rows[1]["age_days"] == 10 and rows[1]["overdue"] is False


def test_open_bills_unknown_or_deleted_customer(employee, db):
    assert employee.get("/api/customers/999/open-bills").status_code == 404
    cid = add_customer(db, deleted_at=datetime.now(UTC))
    assert employee.get(f"/api/customers/{cid}/open-bills").status_code == 404


def test_insights_need_login(client, db):
    cid = add_customer(db)
    for path in ("open-bills", "receipts", "timeline"):
        assert client.get(f"/api/customers/{cid}/{path}").status_code == 401
    assert client.get("/api/promises").status_code == 401


# ---------------------------------------------------------------- receipts
def test_receipts_newest_first_and_since_last_call(employee, db):
    cid = add_customer(db)
    add_reminder(db, cid, days_ago=5)
    add_reminder(db, cid, days_ago=9)
    add_reminder(db, cid, days_ago=2, deleted_at=datetime.now(UTC))  # deleted: ignored
    add_receipt(db, cid, 12, 100, "r1")
    add_receipt(db, cid, 5, 200, "r2")  # same day as the call: not "since"
    add_receipt(db, cid, 3, 300, "r3")
    add_receipt(db, cid, 1, 400, "r4")
    data = employee.get(f"/api/customers/{cid}/receipts").json()
    assert [r["amount"] for r in data["receipts"]] == [400, 300, 200, 100]
    assert [r["amount"] for r in data["since_last_call"]] == [400, 300]
    assert data["last_call_date"] == (T - timedelta(days=5)).isoformat()
    for key in ("id", "receipt_date", "amount", "voucher", "narration"):
        assert key in data["receipts"][0]


def test_receipts_limit_and_never_called(employee, db):
    cid = add_customer(db)
    for n in range(5):
        add_receipt(db, cid, n, 100 + n, f"r{n}")
    data = employee.get(f"/api/customers/{cid}/receipts", params={"limit": 2}).json()
    assert [r["amount"] for r in data["receipts"]] == [100, 101]
    assert data["since_last_call"] == [] and data["last_call_date"] is None


# ---------------------------------------------------------------- timeline
def test_timeline_merges_all_kinds_newest_first(employee, db):
    cid = add_customer(db)
    add_reminder(db, cid, days_ago=6, next_in=1, outcome="will_pay", promise_amount=5000,
                 notes="will pay friday")
    add_reminder(db, cid, days_ago=1, outcome="not_picking", notes="")
    add_reminder(db, cid, days_ago=0, notes="deleted", deleted_at=datetime.now(UTC))
    add_receipt(db, cid, 4, 2500, "r1")
    db.add_all([
        TimelineEvent(customer_id=cid, ts=datetime.now(UTC) - timedelta(days=3, hours=1),
                      kind="whatsapp_in", summary="payment kar diya", source_key="e1"),
        TimelineEvent(customer_id=cid, ts=datetime.now(UTC) - timedelta(days=2),
                      kind="sale", summary="Bill S1 ₹1,200", source_key="sale:T:S1"),
        Escalation(customer_id=cid, raised_by=uid(db), reason="not paying",
                   raised_at=datetime.now(UTC) - timedelta(hours=5), status="open"),
        Dispute(customer_id=cid, kind="rate_difference", amount=150, bill_no="B9", notes="rate",
                raised_by=uid(db), raised_at=datetime.now(UTC) - timedelta(hours=2), status="open"),
    ])
    db.commit()
    items = employee.get(f"/api/customers/{cid}/timeline").json()
    kinds = [i["kind"] for i in items]
    assert kinds == ["dispute", "escalation", "call", "sale", "whatsapp_in", "receipt", "call"]
    by_kind = {}
    for i in items:
        by_kind.setdefault(i["kind"], []).append(i)
    promise_call = by_kind["call"][1]
    assert "will pay friday" in promise_call["summary"]
    assert "5,000" in promise_call["summary"]
    assert promise_call["by"] == "employee"
    assert by_kind["call"][0]["summary"].startswith("Not picking")
    assert "2,500" in by_kind["receipt"][0]["summary"]
    assert "not paying" in by_kind["escalation"][0]["summary"]
    assert by_kind["escalation"][0]["by"] == "employee"
    assert "B9" in by_kind["dispute"][0]["summary"]
    assert all(set(i) >= {"ts", "kind", "summary"} for i in items)


def test_timeline_limit(employee, db):
    cid = add_customer(db)
    for n in range(5):
        add_receipt(db, cid, n, 100 + n, f"r{n}")
    items = employee.get(f"/api/customers/{cid}/timeline", params={"limit": 3}).json()
    assert len(items) == 3
    assert "100" in items[0]["summary"]


def test_timeline_unknown_customer(employee):
    assert employee.get("/api/customers/999/timeline").status_code == 404


# ---------------------------------------------------------------- promises
def test_promises_due_broken_kept(employee, db):
    a = add_customer(db, "Due Store")
    b = add_customer(db, "Broken Store")
    c = add_customer(db, "Kept Store")
    d = add_customer(db, "Future Store")
    e = add_customer(db, "Deleted Store", deleted_at=datetime.now(UTC))
    old = add_customer(db, "Old Broken Store")
    due = add_reminder(db, a, 5, next_in=0, outcome="will_pay", promise_amount=1000)
    add_reminder(db, b, 10, next_in=-5, outcome="will_pay", promise_status="broken")
    add_reminder(db, c, 10, next_in=-5, outcome="will_pay", promise_status="kept")
    add_reminder(db, d, 1, next_in=4, outcome="will_pay", promise_status="pending")
    add_reminder(db, e, 5, next_in=-1, outcome="will_pay")
    add_reminder(db, old, 70, next_in=-60, outcome="will_pay", promise_status="broken")
    add_reminder(db, a, 5, next_in=-1, outcome="not_picking")

    rows = employee.get("/api/promises", params={"status": "due"}).json()
    assert [r["customer_name"] for r in rows] == ["Due Store"]
    row = rows[0]
    assert row["id"] == due and row["customer_id"] == a and row["amount"] == 1000
    assert row["promised_on"] == (T - timedelta(days=5)).isoformat()
    assert row["pay_by"] == T.isoformat()
    assert row["by"] == "employee" and row["status"] == "pending"

    names = [r["customer_name"] for r in employee.get("/api/promises?status=broken").json()]
    assert names == ["Broken Store"]
    names = [r["customer_name"] for r in employee.get("/api/promises?status=kept").json()]
    assert names == ["Kept Store"]
    assert employee.get("/api/promises?status=nope").status_code == 422


def test_promises_due_by_default_sorted_by_pay_by(employee, db):
    a = add_customer(db, "Later")
    b = add_customer(db, "Earlier")
    add_reminder(db, a, 5, next_in=0, outcome="will_pay")
    add_reminder(db, b, 5, next_in=-3, outcome="will_pay")
    names = [r["customer_name"] for r in employee.get("/api/promises").json()]
    assert names == ["Earlier", "Later"]
