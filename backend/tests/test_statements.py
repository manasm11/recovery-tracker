from datetime import timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.models import Customer, OpenBill, Reminder
from app.services import today_ist


def _cust(c):
    body = {"name": "Test Medical Store", "phone": "9000000001"}
    return c.post("/api/customers", json=body).json()["id"]


def _bills(db, cid, n=2):
    today = today_ist()
    for i in range(n):
        db.add(OpenBill(
            customer_id=cid, bill_no=f"B{i + 1}", bill_date=today - timedelta(days=40 - i),
            amount=1000 * (i + 1), balance=500 * (i + 1),
        ))
    c = db.get(Customer, cid)
    c.balance = sum(500 * (i + 1) for i in range(n))
    db.commit()


def test_pdf(employee, db):
    cid = _cust(employee)
    _bills(db, cid)
    r = employee.get(f"/api/customers/{cid}/statement.pdf")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")


def test_pdf_without_bills(employee, db):
    cid = _cust(employee)
    c = db.get(Customer, cid)
    c.balance = 1234
    db.commit()
    assert employee.get(f"/api/customers/{cid}/statement.pdf").content.startswith(b"%PDF")


def test_pdf_requires_login_and_customer(employee):
    assert employee.get("/api/customers/9999/statement.pdf").status_code == 404
    with TestClient(app) as anon:
        assert anon.get("/api/customers/1/statement.pdf").status_code == 401


def test_text(employee, db):
    cid = _cust(employee)
    _bills(db, cid, n=12)
    t = employee.get(f"/api/customers/{cid}/statement-text").json()["text"]
    assert "Test Medical Store" in t
    assert "B1" in t and "B10" in t and "B11" not in t
    assert "Kindly" in t


def test_send_pdf(employee, db):
    cid = _cust(employee)
    _bills(db, cid)
    with patch("app.whatsapp.is_connected", return_value=True), \
         patch("app.whatsapp.send_document", return_value=True) as sd:
        r = employee.post(f"/api/customers/{cid}/statement/send", json={"phone": "9000000001"})
    assert r.status_code == 200, r.text
    assert sd.call_args[0][0] == "9000000001"
    assert sd.call_args[0][1].startswith(b"%PDF")
    assert db.query(Reminder).filter(Reminder.notes.like("[WhatsApp] Statement sent%")).count() == 1


def test_send_pdf_other_number_refused(employee):
    cid = _cust(employee)
    with patch("app.whatsapp.is_connected", return_value=True), \
         patch("app.whatsapp.send_document", return_value=True) as sd:
        r = employee.post(f"/api/customers/{cid}/statement/send", json={"phone": "9000000099"})
    assert r.status_code == 400
    assert not sd.called


def test_send_pdf_not_connected(employee):
    cid = _cust(employee)
    with patch("app.whatsapp.is_connected", return_value=False):
        r = employee.post(f"/api/customers/{cid}/statement/send", json={"phone": "9000000001"})
    assert r.status_code == 503


def test_pdf_non_latin_name(employee, db):
    body = {"name": "मेडिकल Test", "phone": "9000000001"}
    cid = employee.post("/api/customers", json=body).json()["id"]
    assert employee.get(f"/api/customers/{cid}/statement.pdf").status_code == 200
