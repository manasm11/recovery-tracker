# ruff: noqa: E501
from datetime import timedelta

from app.models import Alert, Customer, Escalation, Reminder, User
from app.services import today_ist


def _cust(db, name="Test Medical Store", **kw):
    c = Customer(name=name, phone="9000000001", balance=5000, overdue_amount=3000, **kw)
    db.add(c)
    db.commit()
    return c.id


def _esc(client, cid, reason="Not paying"):
    return client.post("/api/escalations", json={"customer_id": cid, "reason": reason})


# ---------------- escalations ----------------
def test_escalate_requires_login(client, db):
    cid = _cust(db)
    assert _esc(client, cid).status_code == 401


def test_escalate_ok_and_validation(employee, db):
    cid = _cust(db)
    assert _esc(employee, cid, "   ").status_code == 422
    assert _esc(employee, cid, "x" * 501).status_code == 422
    assert _esc(employee, 9999).status_code == 404
    r = _esc(employee, cid, "  rude  ")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reason"] == "rude"
    assert body["status"] == "open"
    assert body["customer_name"] == "Test Medical Store"
    assert body["raised_by_name"] == "employee"
    assert body["balance"] == 5000
    assert body["overdue_amount"] == 3000
    assert _esc(employee, cid).status_code == 409


def test_escalate_deleted_customer_404(employee, db):
    from datetime import UTC, datetime

    cid = _cust(db, deleted_at=datetime.now(UTC))
    assert _esc(employee, cid).status_code == 404


def test_list_visibility(employee, admin, db):
    a = _cust(db, "A Store")
    b = _cust(db, "B Store")
    _esc(employee, a)
    # an escalation by the admin user is invisible to the employee
    assert _esc(admin, b).status_code == 200
    assert len(admin.get("/api/escalations").json()) == 2
    mine = employee.get("/api/escalations").json()
    assert [e["customer_id"] for e in mine] == [a]
    assert admin.get("/api/escalations?status=handled").json() == []
    assert len(admin.get("/api/escalations?status=all").json()) == 2


def test_handle_admin_only_and_reminder(employee, admin, db):
    cid = _cust(db)
    eid = _esc(employee, cid).json()["id"]
    assert employee.post(f"/api/escalations/{eid}/handle", json={"note": "ok"}).status_code == 403
    today = today_ist()
    bad = admin.post(f"/api/escalations/{eid}/handle", json={"note": "ok", "next_date": str(today)})
    assert bad.status_code == 422
    bad = admin.post(
        f"/api/escalations/{eid}/handle",
        json={"note": "ok", "next_date": str(today + timedelta(days=61))},
    )
    assert bad.status_code == 422
    nd = today + timedelta(days=5)
    r = admin.post(f"/api/escalations/{eid}/handle", json={"note": "spoke", "next_date": str(nd)})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "handled"
    assert r.json()["resolved_by_name"] == "admin"
    db.expire_all()
    rem = db.query(Reminder).filter(Reminder.customer_id == cid).one()
    assert rem.notes == "[Owner] spoke"
    assert rem.next_date == nd
    assert rem.reminder_date == today
    assert rem.outcome == "other"
    # not open any more
    assert admin.post(f"/api/escalations/{eid}/handle", json={"note": "x"}).status_code == 409
    assert admin.post(f"/api/escalations/{eid}/return", json={"note": "x"}).status_code == 409
    # may escalate again
    assert _esc(employee, cid).status_code == 200


def test_handle_without_date_no_reminder(employee, admin, db):
    cid = _cust(db)
    eid = _esc(employee, cid).json()["id"]
    assert admin.post(f"/api/escalations/{eid}/handle", json={"note": "done"}).status_code == 200
    assert db.query(Reminder).count() == 0


def test_return_needs_note(employee, admin, db):
    cid = _cust(db)
    eid = _esc(employee, cid).json()["id"]
    assert employee.post(f"/api/escalations/{eid}/return", json={"note": "n"}).status_code == 403
    assert admin.post(f"/api/escalations/{eid}/return", json={"note": " "}).status_code == 422
    r = admin.post(f"/api/escalations/{eid}/return", json={"note": "call again"})
    assert r.status_code == 200
    assert r.json()["status"] == "returned"
    assert r.json()["resolution_note"] == "call again"
    assert admin.post("/api/escalations/999/return", json={"note": "n"}).status_code == 404


def test_customer_escalation_history(employee, admin, db):
    cid = _cust(db)
    eid = _esc(employee, cid).json()["id"]
    admin.post(f"/api/escalations/{eid}/return", json={"note": "back"})
    _esc(employee, cid, "again")
    rows = employee.get(f"/api/customers/{cid}/escalations").json()
    assert [r["reason"] for r in rows] == ["again", "Not paying"]
    assert employee.get("/api/customers/9999/escalations").status_code == 404


# ---------------- disputes ----------------
def test_dispute_flow(employee, admin, db):
    cid = _cust(db)
    r = employee.post(
        "/api/disputes",
        json={
            "customer_id": cid,
            "kind": "rate_difference",
            "amount": 250,
            "bill_no": "B1",
            "notes": "rate higher",
        },
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["assigned_role"] == "owner"
    assert d["customer_name"] == "Test Medical Store"
    assert d["raised_by_name"] == "employee"
    bad = employee.post("/api/disputes", json={"customer_id": cid, "kind": "zzz", "notes": "n"})
    assert bad.status_code == 422
    bad = employee.post("/api/disputes", json={"customer_id": 9999, "kind": "other", "notes": "n"})
    assert bad.status_code == 404
    r2 = employee.post(
        "/api/disputes",
        json={
            "customer_id": cid,
            "kind": "breakage_expiry",
            "notes": "cn",
            "assigned_role": "accounts",
        },
    )
    assert r2.json()["assigned_role"] == "accounts"
    assert len(employee.get("/api/disputes").json()) == 2
    assert [x["id"] for x in employee.get("/api/disputes?assigned_role=accounts").json()] == [
        r2.json()["id"]
    ]
    did = d["id"]
    assert (
        employee.post(f"/api/disputes/{did}/resolve", json={"resolution": "ok"}).status_code == 403
    )
    assert admin.post(f"/api/disputes/{did}/resolve", json={"resolution": " "}).status_code == 422
    res = admin.post(f"/api/disputes/{did}/resolve", json={"resolution": "credit note made"})
    assert res.status_code == 200
    assert res.json()["status"] == "resolved"
    assert admin.post(f"/api/disputes/{did}/resolve", json={"resolution": "x"}).status_code == 409
    assert len(employee.get("/api/disputes").json()) == 1
    assert len(employee.get("/api/disputes?status=resolved").json()) == 1
    assert len(employee.get("/api/disputes?status=all").json()) == 2
    assert len(employee.get(f"/api/customers/{cid}/disputes").json()) == 2


# ---------------- holds ----------------
def test_hold_on_off(employee, admin, db):
    cid = _cust(db)
    assert (
        employee.patch(
            f"/api/customers/{cid}/hold", json={"on_hold": True, "reason": "x"}
        ).status_code
        == 403
    )
    assert admin.patch(f"/api/customers/{cid}/hold", json={"on_hold": True}).status_code == 422
    assert (
        admin.patch(f"/api/customers/{cid}/hold", json={"on_hold": True, "reason": " "}).status_code
        == 422
    )
    assert (
        admin.patch("/api/customers/9999/hold", json={"on_hold": True, "reason": "x"}).status_code
        == 404
    )
    r = admin.patch(f"/api/customers/{cid}/hold", json={"on_hold": True, "reason": "unpaid"})
    assert r.status_code == 200, r.text
    rows = employee.get("/api/holds").json()
    assert len(rows) == 1
    row = rows[0]
    assert row["customer_id"] == cid
    assert row["reason"] == "unpaid"
    assert row["set_by_name"] == "admin"
    assert row["since"] is not None
    assert row["balance"] == 5000
    assert row["overdue_amount"] == 3000
    r = admin.patch(f"/api/customers/{cid}/hold", json={"on_hold": False})
    assert r.status_code == 200
    assert employee.get("/api/holds").json() == []
    db.expire_all()
    c = db.get(Customer, cid)
    assert (
        not c.on_hold and c.hold_reason is None and c.hold_set_at is None and c.hold_set_by is None
    )


# ---------------- alerts + summary ----------------
def test_alerts(employee, admin, db):
    cid = _cust(db)
    for i in range(3):
        db.add(Alert(kind="held_customer_billed", customer_id=cid, message=f"m{i}"))
    db.commit()
    assert employee.get("/api/alerts").status_code == 403
    rows = admin.get("/api/alerts").json()
    assert len(rows) == 3
    assert rows[0]["message"] == "m2"
    assert rows[0]["customer_name"] == "Test Medical Store"
    aid = rows[0]["id"]
    assert employee.post(f"/api/alerts/{aid}/seen").status_code == 403
    assert admin.post(f"/api/alerts/{aid}/seen").status_code == 200
    assert len(admin.get("/api/alerts").json()) == 2
    assert len(admin.get("/api/alerts?unseen=false").json()) == 3
    assert admin.post("/api/alerts/999/seen").status_code == 404
    assert admin.post("/api/alerts/seen-all").status_code == 200
    assert admin.get("/api/alerts").json() == []


def test_summary(employee, admin, db):
    a = _cust(db, "A Store")
    b = _cust(db, "B Store")
    c = _cust(db, "C Store")
    _esc(employee, a)
    eb = _esc(employee, b).json()["id"]
    admin.post(f"/api/escalations/{eb}/return", json={"note": "call him"})
    employee.post("/api/disputes", json={"customer_id": a, "kind": "other", "notes": "n"})
    admin.patch(f"/api/customers/{c}/hold", json={"on_hold": True, "reason": "r"})
    db.add(Alert(kind="sync", message="hi"))
    db.commit()
    s = employee.get("/api/owner/summary").json()
    assert s["open_escalations"] == 1
    assert s["open_disputes"] == 1
    assert s["on_hold"] == 1
    assert s["unseen_alerts"] == 1
    assert len(s["my_returned_7d"]) == 1
    m = s["my_returned_7d"][0]
    assert m["customer_name"] == "B Store"
    assert m["resolution_note"] == "call him"
    assert m["id"] == eb
    # old returned ones drop out; admin sees none of the employee's
    e = db.get(Escalation, eb)
    from datetime import UTC, datetime

    e.resolved_at = datetime.now(UTC) - timedelta(days=8)
    db.commit()
    assert employee.get("/api/owner/summary").json()["my_returned_7d"] == []
    assert admin.get("/api/owner/summary").json()["my_returned_7d"] == []
    assert db.query(User).count() >= 2
