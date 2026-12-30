"""GET /api/dashboard/today: priority-ordered call list. Made-up data only."""

from datetime import UTC, datetime, timedelta

from app.models import Customer, Dispute, Escalation, Reminder, User
from app.security import hash_password
from app.services import today_ist

T = today_ist()


def add_customer(db, name, **fields):
    c = Customer(name=name, phone=fields.pop("phone", "9000000001"), **fields)
    db.add(c)
    db.commit()
    return c.id


def uid(db, username="employee"):
    return db.query(User).filter(User.username == username).one().id


def call(db, cid, days_ago=5, next_in=None, outcome=None, status=None, amount=None,
         username="employee", notes="test note"):
    r = Reminder(
        customer_id=cid,
        reminder_date=T - timedelta(days=days_ago),
        next_date=None if next_in is None else T + timedelta(days=next_in),
        notes=notes,
        outcome=outcome,
        promise_amount=amount,
        promise_status=status,
        created_by=uid(db, username),
    )
    db.add(r)
    db.commit()
    return r.id


def today(client, **params):
    r = client.get("/api/dashboard/today", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def by_name(items):
    return {i["name"]: i for i in items}


def test_promise_due_is_group_1(employee, db):
    a = add_customer(db, "Promise Yesterday", overdue_amount=0)
    b = add_customer(db, "Promise Today", overdue_amount=100)
    c = add_customer(db, "Promise No Amount")
    call(db, a, days_ago=5, next_in=-1, outcome="will_pay", amount=5000)
    call(db, b, days_ago=5, next_in=0, outcome="will_pay", amount=125000, status="pending")
    call(db, c, days_ago=5, next_in=0, outcome="will_pay")
    items = by_name(today(employee))
    assert items["Promise Yesterday"]["group"] == 1
    assert items["Promise Yesterday"]["reason"].startswith("Promised ₹5,000 by ")
    assert items["Promise Today"]["reason"].startswith("Promised ₹1,25,000 by ")
    assert items["Promise No Amount"]["reason"].startswith("Promised by ")


def test_promise_broken_recently_is_group_2(employee, db):
    a = add_customer(db, "Broke Recently", overdue_amount=500)
    b = add_customer(db, "Broke Long Ago", overdue_amount=500)
    call(db, a, days_ago=10, next_in=-5, outcome="will_pay", status="broken", amount=1000)
    call(db, b, days_ago=60, next_in=-40, outcome="will_pay", status="broken", amount=1000)
    items = by_name(today(employee))
    assert items["Broke Recently"]["group"] == 2
    assert items["Broke Recently"]["reason"] == "Promise broken"
    assert items["Broke Long Ago"]["group"] == 3
    assert items["Broke Long Ago"]["reason"] == "Call date passed 40 days"


def test_call_date_today_or_passed_is_group_3(employee, db):
    a = add_customer(db, "Due Today")
    b = add_customer(db, "Due Three Days Ago")
    c = add_customer(db, "Due Yesterday")
    call(db, a, next_in=0)
    call(db, b, next_in=-3)
    call(db, c, next_in=-1)
    items = by_name(today(employee))
    assert items["Due Today"]["group"] == 3
    assert items["Due Today"]["reason"] == "Call date today"
    assert items["Due Three Days Ago"]["reason"] == "Call date passed 3 days"
    assert items["Due Yesterday"]["reason"] == "Call date passed 1 day"


def test_kept_promise_falls_back_to_call_date(employee, db):
    a = add_customer(db, "Kept Store", overdue_amount=0)
    call(db, a, days_ago=6, next_in=-2, outcome="will_pay", status="kept")
    assert by_name(today(employee))["Kept Store"]["group"] == 3


def test_overdue_without_call_date_is_group_4(employee, db):
    a = add_customer(db, "Never Called", overdue_amount=12000, oldest_due_days=75)
    b = add_customer(db, "No Next Date", overdue_amount=500)
    add_customer(db, "Never Called Nothing Due", overdue_amount=0)
    add_customer(db, "Never Called Not Synced", balance=9000)
    c = add_customer(db, "Overdue No Oldest", overdue_amount=300)
    call(db, b, days_ago=3)
    items = by_name(today(employee))
    assert items["Never Called"]["group"] == 4
    assert items["Never Called"]["reason"] == "Overdue ₹12,000, oldest 75 days"
    assert items["No Next Date"]["group"] == 4
    assert items["Overdue No Oldest"]["reason"] == "Overdue ₹300"
    assert "Never Called Nothing Due" not in items
    assert "Never Called Not Synced" not in items
    assert a and c


def test_zero_overdue_skipped_unless_promise_or_call_date(employee, db):
    a = add_customer(db, "Broken Zero Called Since", overdue_amount=0)
    b = add_customer(db, "Call Date Zero", overdue_amount=0)
    c = add_customer(db, "Promise Zero", overdue_amount=0)
    d = add_customer(db, "Broken Unknown")  # overdue unknown (not synced): kept
    e = add_customer(db, "Broken Zero Call Date Passed", overdue_amount=0)
    f = add_customer(db, "No Next Date Zero", overdue_amount=0)
    # broken promise, then a later call without a next date: only group 2 applies -> skipped
    call(db, a, days_ago=10, next_in=-5, outcome="will_pay", status="broken")
    call(db, a, days_ago=2)
    call(db, b, next_in=-2)
    call(db, c, next_in=0, outcome="will_pay")
    call(db, d, days_ago=10, next_in=-5, outcome="will_pay", status="broken")
    # broken promise whose date is also the call date: group 3 applies -> shown as group 2
    call(db, e, days_ago=10, next_in=-5, outcome="will_pay", status="broken")
    call(db, f, days_ago=3)
    items = by_name(today(employee))
    assert "Broken Zero Called Since" not in items
    assert "No Next Date Zero" not in items
    assert items["Call Date Zero"]["group"] == 3
    assert items["Promise Zero"]["group"] == 1
    assert items["Broken Unknown"]["group"] == 2
    assert items["Broken Zero Call Date Passed"]["group"] == 2


def test_later_call_after_broken_promise_keeps_group_2(employee, db):
    a = add_customer(db, "Broke Then Called", overdue_amount=700)
    call(db, a, days_ago=10, next_in=-5, outcome="will_pay", status="broken")
    call(db, a, days_ago=3, next_in=-1, outcome="not_picking")
    item = by_name(today(employee))["Broke Then Called"]
    assert item["group"] == 2 and item["reason"] == "Promise broken"


def test_future_call_date_keeps_customer_off_the_list(employee, db):
    a = add_customer(db, "Scheduled", overdue_amount=9000)
    call(db, a, days_ago=8, next_in=-1, outcome="will_pay")  # older promise, due
    call(db, a, days_ago=1, next_in=3)  # later call set a future date
    assert "Scheduled" not in by_name(today(employee))


def test_called_today_is_off_the_list(employee, db):
    a = add_customer(db, "Called Today", overdue_amount=9000)
    call(db, a, days_ago=0)
    assert "Called Today" not in by_name(today(employee))


def test_order_by_group_then_overdue_then_balance(employee, db):
    rows = [
        ("G4 big", dict(overdue_amount=50000), None),
        ("G4 small", dict(overdue_amount=100), None),
        ("G3 small", dict(overdue_amount=100), -1),
        ("G3 big", dict(overdue_amount=9000), -1),
        ("G3 tie low balance", dict(overdue_amount=500, balance=600), -1),
        ("G3 tie high balance", dict(overdue_amount=500, balance=6000), -1),
    ]
    for name, fields, next_in in rows:
        cid = add_customer(db, name, **fields)
        if next_in is not None:
            call(db, cid, next_in=next_in)
    p = add_customer(db, "G1 promise", overdue_amount=10)
    call(db, p, next_in=0, outcome="will_pay")
    names = [i["name"] for i in today(employee)]
    assert names == [
        "G1 promise",
        "G3 big",
        "G3 tie high balance",
        "G3 tie low balance",
        "G3 small",
        "G4 big",
        "G4 small",
    ]


def test_excludes_escalated_disputed_and_deleted(employee, db):
    e = add_customer(db, "Escalated", overdue_amount=100)
    d = add_customer(db, "Disputed", overdue_amount=100)
    h = add_customer(db, "Escalation Handled", overdue_amount=100)
    add_customer(db, "Deleted", overdue_amount=100, deleted_at=datetime.now(UTC))
    db.add_all([
        Escalation(customer_id=e, reason="x", status="open"),
        Dispute(customer_id=d, kind="other", status="open"),
        Escalation(customer_id=h, reason="x", status="handled"),
    ])
    db.commit()
    names = set(by_name(today(employee)))
    assert names == {"Escalation Handled"}


def _second_employee(db):
    u = User(username="staff2", password_hash=hash_password("staff2-pass"), role="employee")
    db.add(u)
    db.commit()
    return u.id


def test_employee_sees_own_and_unassigned(employee, db):
    other = _second_employee(db)
    add_customer(db, "Mine", overdue_amount=100, assigned_to=uid(db))
    add_customer(db, "Unassigned", overdue_amount=100)
    add_customer(db, "Theirs", overdue_amount=100, assigned_to=other)
    assert set(by_name(today(employee))) == {"Mine", "Unassigned"}


def test_admin_sees_all_or_one_employee(admin, db):
    other = _second_employee(db)
    add_customer(db, "Mine", overdue_amount=100, assigned_to=uid(db))
    add_customer(db, "Unassigned", overdue_amount=100)
    add_customer(db, "Theirs", overdue_amount=100, assigned_to=other)
    assert set(by_name(today(admin))) == {"Mine", "Unassigned", "Theirs"}
    assert set(by_name(today(admin, user_id=other))) == {"Unassigned", "Theirs"}


def test_employee_cannot_view_another_users_list(employee, db):
    other = _second_employee(db)
    assert employee.get("/api/dashboard/today", params={"user_id": other}).status_code == 403
    assert employee.get("/api/dashboard/today", params={"user_id": uid(db)}).status_code == 200


def test_limit(employee, db):
    for n in range(5):
        add_customer(db, f"Store {n}", overdue_amount=100 + n)
    items = today(employee, limit=3)
    assert [i["name"] for i in items] == ["Store 4", "Store 3", "Store 2"]
    assert len(today(employee)) == 5


def test_item_fields(employee, db):
    cid = add_customer(db, "Fields Store", overdue_amount=2000, oldest_due_days=40, balance=3000)
    call(db, cid, next_in=-1, notes="said call later")
    item = today(employee)[0]
    for key in ("id", "name", "phone", "balance", "next_date", "last_notes", "status",
                "monopoly_flag", "reason", "group", "overdue_amount", "oldest_due_days"):
        assert key in item
    assert item["last_notes"] == "said call later"
    assert item["status"] == "overdue"
    assert item["overdue_amount"] == 2000 and item["oldest_due_days"] == 40


def test_needs_login(client):
    assert client.get("/api/dashboard/today").status_code == 401
