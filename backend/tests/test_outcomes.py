from datetime import timedelta

from app.services import today_ist


def _cust(c):
    body = {"name": "Test Medical Store", "phone": "9000000001"}
    return c.post("/api/customers", json=body).json()["id"]


def _post(c, cid, **kw):
    return c.post(f"/api/customers/{cid}/reminders", json=kw)


def _d(n):
    return (today_ist() + timedelta(days=n)).isoformat()


def test_old_behaviour_needs_notes_and_future_date(employee):
    cid = _cust(employee)
    assert _post(employee, cid, notes="").status_code == 422
    assert _post(employee, cid, notes="x", next_date=_d(0)).status_code == 422
    assert _post(employee, cid, notes="x", next_date=_d(61)).status_code == 422
    r = _post(employee, cid, notes="called", next_date=_d(5))
    assert r.status_code == 201
    assert r.json()["outcome"] is None


def test_will_pay(employee):
    cid = _cust(employee)
    assert _post(employee, cid, outcome="will_pay").status_code == 422
    assert _post(employee, cid, outcome="will_pay", next_date=_d(-1)).status_code == 422
    assert _post(employee, cid, outcome="will_pay", next_date=_d(61)).status_code == 422
    r = _post(employee, cid, outcome="will_pay", next_date=_d(3), promise_amount=0)
    assert r.status_code == 422
    r = _post(employee, cid, outcome="will_pay", next_date=_d(0), promise_amount=5000)
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["promise_status"] == "pending"
    assert b["promise_amount"] == 5000
    assert b["notes"].startswith("Will pay ₹5,000 by ")
    assert b["created_by"] is not None


def test_will_pay_without_amount_and_note_appended(employee):
    cid = _cust(employee)
    b = _post(employee, cid, outcome="will_pay", next_date=_d(7), notes="after Diwali").json()
    assert b["promise_amount"] is None
    assert b["notes"].startswith("Will pay by ")
    assert b["notes"].endswith("after Diwali")


def test_defaults(employee):
    cid = _cust(employee)
    for outcome, days, label in [
        ("not_picking", 1, "Not picking up"),
        ("send_ledger", 1, "Ledger requested"),
        ("payment_done", 3, "Payment done"),
    ]:
        b = _post(employee, cid, outcome=outcome).json()
        assert b["next_date"] == _d(days)
        assert b["notes"].startswith(label)
        assert b["outcome"] == outcome
        assert b["promise_status"] is None


def test_wrong_number_may_have_no_date(employee):
    cid = _cust(employee)
    r = _post(employee, cid, outcome="wrong_number")
    assert r.status_code == 201
    assert r.json()["next_date"] is None
    assert r.json()["notes"].startswith("Wrong number")


def test_dispute_and_other(employee):
    cid = _cust(employee)
    assert _post(employee, cid, outcome="dispute", notes="rate").status_code == 201
    assert _post(employee, cid, outcome="other").status_code == 422  # needs notes
    assert _post(employee, cid, outcome="other", notes="x", next_date=_d(0)).status_code == 422
    assert _post(employee, cid, outcome="other", notes="x", next_date=_d(2)).status_code == 201


def test_promise_amount_only_with_will_pay(employee):
    cid = _cust(employee)
    assert _post(employee, cid, outcome="not_picking", promise_amount=10).status_code == 422
    assert _post(employee, cid, notes="x", next_date=_d(2), promise_amount=10).status_code == 422


def test_unknown_outcome(employee):
    cid = _cust(employee)
    assert _post(employee, cid, outcome="bogus", notes="x").status_code == 422
