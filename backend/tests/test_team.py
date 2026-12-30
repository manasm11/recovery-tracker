from datetime import timedelta

from app.models import Customer, Receipt, Reminder, User
from app.services import today_ist


def _uid(db, name):
    return db.query(User).filter(User.username == name).one().id


def _cust(db, name, area=None, overdue=0.0, balance=0.0, assigned=None, deleted=False):
    from datetime import UTC, datetime

    c = Customer(
        name=name, phone="9000000001", area=area, overdue_amount=overdue,
        balance=balance, assigned_to=assigned,
        deleted_at=datetime.now(UTC) if deleted else None,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def test_areas_requires_admin(employee):
    assert employee.get("/api/team/areas").status_code == 403


def test_areas_grouping(admin, db):
    emp = _uid(db, "employee")
    _cust(db, "A1", area="Civil Lines", overdue=100, balance=150, assigned=emp)
    _cust(db, "A2", area="Civil Lines", overdue=50, balance=60)
    _cust(db, "B1", area="Swaroop Nagar", overdue=500, balance=500)
    _cust(db, "N1", area=None, overdue=10, balance=10)
    _cust(db, "Gone", area="Civil Lines", overdue=999, deleted=True)
    rows = admin.get("/api/team/areas").json()
    assert [r["area"] for r in rows] == ["Swaroop Nagar", "Civil Lines", None]
    cl = rows[1]
    assert cl["customers"] == 2 and cl["balance"] == 210 and cl["overdue"] == 150
    assert cl["unassigned"] == 1
    assert cl["assigned"] == [{"user_id": emp, "username": "employee", "count": 1}]


def test_assign_by_area_and_only_unassigned(admin, db):
    emp = _uid(db, "employee")
    adm = _uid(db, "admin")
    a1 = _cust(db, "A1", area="X", assigned=adm)
    a2 = _cust(db, "A2", area="X")
    body = {"user_id": emp, "areas": ["X"], "only_unassigned": True}
    r = admin.post("/api/team/assign", json=body)
    assert r.json() == {"updated": 1}
    db.expire_all()
    assert db.get(Customer, a1.id).assigned_to == adm
    assert db.get(Customer, a2.id).assigned_to == emp
    r = admin.post("/api/team/assign", json={"user_id": emp, "areas": ["X"]})
    assert r.json() == {"updated": 2}


def test_assign_no_area_and_customer_ids_and_unassign(admin, db):
    emp = _uid(db, "employee")
    n1 = _cust(db, "N1", area=None)
    c1 = _cust(db, "C1", area="Y")
    admin.post("/api/team/assign", json={"user_id": emp, "areas": [None]})
    admin.post("/api/team/assign", json={"user_id": emp, "customer_ids": [c1.id]})
    db.expire_all()
    assert db.get(Customer, n1.id).assigned_to == emp
    assert db.get(Customer, c1.id).assigned_to == emp
    r = admin.post("/api/team/assign", json={"user_id": None, "customer_ids": [c1.id]})
    assert r.json() == {"updated": 1}
    db.expire_all()
    assert db.get(Customer, c1.id).assigned_to is None


def test_assign_validation(admin, employee, db):
    assert admin.post("/api/team/assign", json={"user_id": 1}).status_code == 422
    assert admin.post("/api/team/assign", json={"user_id": 9999, "areas": ["X"]}).status_code == 404
    assert employee.post("/api/team/assign", json={"user_id": 1, "areas": ["X"]}).status_code == 403


def test_set_target(admin, employee, db):
    emp = _uid(db, "employee")
    assert admin.patch(f"/api/team/users/{emp}", json={"daily_target": 40}).status_code == 200
    assert employee.get("/api/team/me").json()["daily_target"] == 40
    assert admin.patch(f"/api/team/users/{emp}", json={"daily_target": 501}).status_code == 422
    assert admin.patch(f"/api/team/users/{emp}", json={"daily_target": -1}).status_code == 422
    admin.patch(f"/api/team/users/{emp}", json={"daily_target": None})
    assert employee.get("/api/team/me").json()["daily_target"] is None
    assert admin.patch("/api/team/users/9999", json={"daily_target": 5}).status_code == 404
    assert employee.patch(f"/api/team/users/{emp}", json={"daily_target": 5}).status_code == 403


def test_me(employee, db):
    emp = _uid(db, "employee")
    c = _cust(db, "C", assigned=emp)
    db.add(Reminder(customer_id=c.id, reminder_date=today_ist(), created_by=emp))
    db.commit()
    me = employee.get("/api/team/me").json()
    assert me == {"daily_target": None, "calls_today": 1, "assigned_customers": 1}


def test_dashboard(admin, employee, db):
    emp = _uid(db, "employee")
    today = today_ist()
    monday = today - timedelta(days=today.weekday())
    c = _cust(db, "C", assigned=emp, overdue=70)
    other = _cust(db, "O", assigned=None)
    last_week = monday - timedelta(days=3)

    def rem(d, **kw):
        db.add(Reminder(customer_id=c.id, reminder_date=d, created_by=emp, **kw))

    rem(today)
    rem(monday, outcome="will_pay", promise_amount=100, promise_status="kept")
    rem(monday, outcome="will_pay", promise_amount=50, promise_status="broken")
    rem(last_week)
    db.add(Reminder(customer_id=c.id, reminder_date=today, created_by=emp, deleted_at=None))
    db.add(Reminder(customer_id=other.id, reminder_date=today, created_by=None))
    db.add(Receipt(customer_id=c.id, receipt_date=monday, amount=300, source_key="k1"))
    db.add(Receipt(customer_id=c.id, receipt_date=last_week, amount=200, source_key="k2"))
    db.add(Receipt(customer_id=other.id, receipt_date=monday, amount=999, source_key="k3"))
    db.commit()
    rows = {r["username"]: r for r in admin.get("/api/team/dashboard").json()}
    e = rows["employee"]
    assert e["assigned_customers"] == 1 and e["assigned_overdue"] == 70
    assert e["calls_today"] == 2
    assert e["promises_this_week"] == {"count": 2, "amount": 150}
    assert e["promises_kept"] == 1 and e["promises_broken"] == 1
    assert e["collected_this_week"] == 300 and e["collected_last_week"] == 200
    assert e["calls_last_week"] == 1
    assert e["calls_this_week"] >= 3
    assert rows["admin"]["calls_today"] == 0
    assert employee.get("/api/team/dashboard").status_code == 403


def test_customers_filters(employee, db):
    emp = _uid(db, "employee")
    _cust(db, "Mine", area="X", assigned=emp)
    _cust(db, "Free", area="X")
    _cust(db, "Other", area="Y", assigned=_uid(db, "admin"))

    def names(q):
        return sorted(i["name"] for i in employee.get("/api/customers" + q).json()["items"])

    assert names("?assigned_to=me") == ["Mine"]
    assert names("?assigned_to=none") == ["Free"]
    assert names(f"?assigned_to={emp}") == ["Mine"]
    assert names("?area=X") == ["Free", "Mine"]
    assert names("?area=X&assigned_to=none") == ["Free"]
    assert employee.get("/api/customers?assigned_to=bogus").status_code == 422
