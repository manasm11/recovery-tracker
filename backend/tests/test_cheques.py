from datetime import timedelta

from app.models import Alert, Reminder
from app.services import today_ist


def _d(n):
    return (today_ist() + timedelta(days=n)).isoformat()


def _cust(c, name="Test Medical Store"):
    return c.post("/api/customers", json={"name": name, "phone": "9000000001"}).json()["id"]


def _chq(c, cid, **kw):
    body = {"cheque_no": "000123", "bank": "Test Bank", "amount": 5000, "cheque_date": _d(0)}
    body.update(kw)
    return c.post(f"/api/customers/{cid}/cheques", json=body)


def test_create_and_list(employee):
    cid = _cust(employee)
    r = _chq(employee, cid)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "pending"
    assert r.json()["customer_id"] == cid
    assert len(employee.get(f"/api/customers/{cid}/cheques").json()) == 1


def test_amount_must_be_positive(employee):
    cid = _cust(employee)
    assert _chq(employee, cid, amount=0).status_code == 422
    assert _chq(employee, cid, amount=-5).status_code == 422


def test_unknown_customer(employee):
    assert _chq(employee, 9999).status_code == 404


def test_global_filters(employee):
    a, b = _cust(employee, "A Store"), _cust(employee, "B Store")
    _chq(employee, a, cheque_date=_d(0), cheque_no="1")
    _chq(employee, a, cheque_date=_d(5), cheque_no="2")
    _chq(employee, b, cheque_date=_d(30), cheque_no="3")
    allp = employee.get("/api/cheques?status=pending&due=all").json()
    assert {c["cheque_no"] for c in allp} == {"1", "2", "3"}
    assert allp[0]["customer_name"]
    assert {c["cheque_no"] for c in employee.get("/api/cheques?due=today").json()} == {"1"}
    assert {c["cheque_no"] for c in employee.get("/api/cheques?due=week").json()} == {"1", "2"}
    assert employee.get("/api/cheques?status=cleared").json() == []
    assert len(employee.get("/api/cheques?status=all&due=all").json()) == 3


def test_status_changes(employee):
    cid = _cust(employee)
    chq = _chq(employee, cid).json()
    r = employee.patch(f"/api/cheques/{chq['id']}", json={"status": "deposited"})
    assert r.status_code == 200
    assert r.json()["status"] == "deposited"
    assert employee.patch(f"/api/cheques/{chq['id']}", json={"status": "weird"}).status_code == 422
    r = employee.patch(f"/api/cheques/{chq['id']}", json={"notes": "given by son"})
    assert r.json()["notes"] == "given by son"
    assert employee.patch("/api/cheques/9999", json={"status": "cleared"}).status_code == 404


def test_bounce_creates_alert_and_reminder(employee, db):
    cid = _cust(employee)
    chq = _chq(employee, cid).json()
    r = employee.patch(f"/api/cheques/{chq['id']}", json={"status": "bounced"})
    assert r.status_code == 200
    alert = db.query(Alert).filter_by(source_key=f"cheque:{chq['id']}:bounced").one()
    assert alert.kind == "cheque_bounced" and alert.customer_id == cid
    rem = db.query(Reminder).filter_by(customer_id=cid).one()
    assert rem.notes == "[Cheque bounced] no 000123"
    assert rem.next_date == today_ist() + timedelta(days=1)
    assert rem.outcome == "other" and rem.created_by is not None
    # repeating the same status does not duplicate
    employee.patch(f"/api/cheques/{chq['id']}", json={"status": "bounced"})
    assert db.query(Alert).count() == 1
    assert db.query(Reminder).count() == 1


def test_requires_login(client):
    assert client.get("/api/cheques").status_code == 401
