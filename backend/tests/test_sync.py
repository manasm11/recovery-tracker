"""POST /api/sync/marg and the sync status endpoints (features 2, 3, 4, 9, 11).

All names, codes and phone numbers here are made up.
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import event

from app.config import get_settings
from app.database import engine
from app.models import (
    Alert,
    Contact,
    Customer,
    Dispute,
    Escalation,
    OpenBill,
    Receipt,
    Reminder,
    SyncRun,
    TimelineEvent,
    User,
)

AS_OF = "2026-12-27"
AS_OF_D = date(2026, 12, 27)


# ---------------------------------------------------------------- helpers
def party(code, name="TEST MEDICAL STORE", station="TESTPUR", balance=1000.0, phones=None,
          credit_days=None):
    return {
        "code": code,
        "name": name,
        "station": station,
        "phones": phones or [],
        "balance": balance,
        "credit_days": credit_days,
    }


def body(parties=(), **kw):
    b = {"export_label": "2026-12-27", "as_of": AS_OF, "full": True, "parties": list(parties)}
    b.update(kw)
    return b


def push(client, headers, payload):
    r = client.post("/api/sync/marg", json=payload, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def add_customer(db, name, phone="", **fields):
    c = Customer(name=name, phone=phone, **fields)
    db.add(c)
    db.commit()
    return c.id


def get(db, cid) -> Customer:
    db.expire_all()
    return db.get(Customer, cid)


def employee_id(db):
    return db.query(User).filter(User.username == "employee").one().id


def add_promise(db, cid, reminder_date, next_date, status=None, outcome="will_pay", amount=5000):
    r = Reminder(
        customer_id=cid,
        reminder_date=reminder_date,
        next_date=next_date,
        notes="test",
        outcome=outcome,
        promise_amount=amount,
        promise_status=status,
        created_by=employee_id(db),
    )
    db.add(r)
    db.commit()
    return r.id


def receipt(code, d, amount=500.0, key=None):
    return {
        "code": code,
        "receipt_date": d,
        "amount": amount,
        "voucher": "R-1",
        "narration": "test",
        "source_key": key or f"R:{code}:{d}:{amount}",
    }


def bill(code, bill_no, d, balance, amount=None):
    return {
        "code": code,
        "bill_no": bill_no,
        "bill_date": d.isoformat() if isinstance(d, date) else d,
        "amount": amount if amount is not None else max(balance, 0),
        "balance": balance,
    }


# ---------------------------------------------------------------- auth
def test_sync_disabled_without_token(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "sync_token", "")
    r = client.post("/api/sync/marg", json=body(), headers={"X-Sync-Token": "anything"})
    assert r.status_code == 503


def test_sync_rejects_missing_or_wrong_token(client):
    assert client.post("/api/sync/marg", json=body()).status_code == 401
    r = client.post("/api/sync/marg", json=body(), headers={"X-Sync-Token": "wrong"})
    assert r.status_code == 401


def test_sync_rejects_bad_token_before_validating_body(client):
    r = client.post("/api/sync/marg", json={"junk": 1}, headers={"X-Sync-Token": "wrong"})
    assert r.status_code == 401


# ---------------------------------------------------------------- matching
def test_creates_new_customer(client, sync_headers, db):
    res = push(client, sync_headers, body([party("T001", phones=["9000000001", "9000000002"])]))
    assert res["created"] == 1 and res["updated"] == 0
    assert res["phones_added"] == 2
    c = db.query(Customer).filter(Customer.marg_code == "T001").one()
    assert c.name == "TEST MEDICAL STORE TESTPUR"
    assert c.area == "TESTPUR"
    assert c.balance == 1000.0
    assert c.credit_days == 30  # settings.default_credit_days
    assert c.marg_synced_at is not None
    assert c.phone == "9000000001"
    assert [(x.contact_name, x.phone) for x in c.contacts] == [("Marg", "9000000002")]
    run = db.get(SyncRun, res["sync_run_id"])
    assert run.ok and run.finished_at is not None and run.export_label == "2026-12-27"
    assert '"created":1' in run.stats.replace(" ", "")


def test_new_customer_name_without_station(client, sync_headers, db):
    push(client, sync_headers, body([party("T001", name="TEST AGENCY", station="")]))
    assert db.query(Customer).one().name == "TEST AGENCY"


def test_match_by_marg_code_keeps_staff_edited_name(client, sync_headers, db):
    cid = add_customer(db, "Test Store (old shop)", marg_code="T001", area="OLDAREA", balance=5)
    res = push(client, sync_headers, body([party("T001", station="NEWAREA", balance=2500)]))
    assert res["updated"] == 1 and res["created"] == 0
    c = get(db, cid)
    assert c.name == "Test Store (old shop)"
    assert c.area == "NEWAREA"
    assert c.balance == 2500


def test_match_by_normalised_name(client, sync_headers, db):
    cid = add_customer(db, "Test Medical-Store, Testpur")
    res = push(client, sync_headers, body([party("T001")]))
    assert res["updated"] == 1 and res["created"] == 0
    assert get(db, cid).marg_code == "T001"


def test_name_match_ignores_customers_linked_to_another_code(client, sync_headers, db):
    cid = add_customer(db, "TEST MEDICAL STORE TESTPUR", marg_code="OTHER")
    res = push(client, sync_headers, body([party("T001"), party("OTHER", name="X")], full=False))
    assert res["created"] == 1  # T001 is a new customer
    assert get(db, cid).marg_code == "OTHER"


def test_name_match_prefers_active_over_deleted(client, sync_headers, db):
    gone = add_customer(db, "TEST MEDICAL STORE TESTPUR", deleted_at=datetime.now(UTC))
    live = add_customer(db, "TEST MEDICAL STORE TESTPUR")
    push(client, sync_headers, body([party("T001")]))
    assert get(db, live).marg_code == "T001"
    g = get(db, gone)
    assert g.marg_code is None and g.deleted_at is not None


def test_link_takes_priority_and_moves_code(client, sync_headers, db):
    wrong = add_customer(db, "TEST MEDICAL STORE TESTPUR", marg_code="T001")
    right = add_customer(db, "Some Other Name")
    res = push(
        client,
        sync_headers,
        body([party("T001")], links=[{"customer_id": right, "code": "T001"}], full=False),
    )
    assert get(db, right).marg_code == "T001"
    assert get(db, right).balance == 1000
    assert get(db, wrong).marg_code is None
    assert any("T001" in w for w in res["warnings"])


def test_link_to_unknown_customer_is_a_warning(client, sync_headers, db):
    links = [{"customer_id": 999, "code": "T001"}]
    res = push(client, sync_headers, body([party("T001")], links=links))
    assert res["created"] == 1
    assert any("999" in w for w in res["warnings"])


def test_each_customer_matched_once(client, sync_headers, db):
    cid = add_customer(db, "TEST MEDICAL STORE TESTPUR")
    res = push(client, sync_headers, body([party("T001"), party("T002")]))
    assert res["updated"] == 1 and res["created"] == 1
    assert get(db, cid).marg_code == "T001"


@pytest.mark.parametrize("reason", [None, "sync_paid_up", "sync_not_in_marg"])
def test_restores_sync_deleted_customer(client, sync_headers, db, reason):
    cid = add_customer(
        db, "Test Store", marg_code="T001", deleted_at=datetime.now(UTC), deleted_reason=reason
    )
    res = push(client, sync_headers, body([party("T001", balance=700)]))
    assert res["restored"] == 1
    c = get(db, cid)
    assert c.deleted_at is None and c.deleted_reason is None and c.balance == 700


def test_restores_name_matched_deleted_customer(client, sync_headers, db):
    cid = add_customer(db, "TEST MEDICAL STORE TESTPUR", deleted_at=datetime.now(UTC))
    res = push(client, sync_headers, body([party("T001")]))
    assert res["restored"] == 1 and res["created"] == 0
    assert get(db, cid).deleted_at is None


def test_never_restores_manually_deleted_customer(client, sync_headers, db):
    cid = add_customer(
        db, "Test Store", marg_code="T001", deleted_at=datetime.now(UTC), deleted_reason="manual"
    )
    res = push(client, sync_headers, body([party("T001")]))
    assert res["restored"] == 0 and res["created"] == 0
    c = get(db, cid)
    assert c.deleted_at is not None and c.deleted_reason == "manual"
    assert any("T001" in w and "hand" in w for w in res["warnings"])
    assert db.query(Customer).count() == 1


def test_manual_deleted_name_match_not_restored_nor_duplicated(client, sync_headers, db):
    add_customer(
        db, "TEST MEDICAL STORE TESTPUR", deleted_at=datetime.now(UTC), deleted_reason="manual"
    )
    res = push(client, sync_headers, body([party("T001")]))
    assert res["created"] == 0 and res["restored"] == 0
    assert db.query(Customer).count() == 1


def test_deleted_customer_with_no_balance_stays_deleted(client, sync_headers, db):
    cid = add_customer(
        db, "Test Store", marg_code="T001", deleted_at=datetime.now(UTC),
        deleted_reason="sync_paid_up",
    )
    res = push(client, sync_headers, body([party("T001", balance=0.5)]))
    assert res["restored"] == 0
    assert get(db, cid).deleted_at is not None


def test_party_without_balance_is_not_created(client, sync_headers, db):
    res = push(client, sync_headers, body([party("T001", balance=0)]))
    assert res["created"] == 0
    assert db.query(Customer).count() == 0


# ---------------------------------------------------------------- credit days, phones
def test_credit_days_rules(client, sync_headers, db):
    a = add_customer(db, "A", marg_code="A1", credit_days=45)
    b = add_customer(db, "B", marg_code="B1", credit_days=45)
    c = add_customer(db, "C", marg_code="C1")
    push(client, sync_headers, body([party("A1", credit_days=15), party("B1"), party("C1")]))
    assert get(db, a).credit_days == 15
    assert get(db, b).credit_days == 45
    assert get(db, c).credit_days == 30


def test_phones_added_once_never_deleted(client, sync_headers, db):
    cid = add_customer(db, "Test Store", phone="+91 90000 00001", marg_code="T001")
    db.add_all([
        Contact(customer_id=cid, contact_name="Owner", phone="9000000002"),
        Contact(customer_id=cid, contact_name="Gone", phone="9000000003",
                deleted_at=datetime.now(UTC)),
        Contact(customer_id=cid, contact_name="Staff", phone="9000000009"),
    ])
    db.commit()
    phones = ["9000000001", "9000000002", "9000000003", "9000000004"]
    res = push(client, sync_headers, body([party("T001", phones=phones)]))
    assert res["phones_added"] == 1
    c = get(db, cid)
    assert c.phone == "+91 90000 00001"
    active = sorted((x.contact_name, x.phone) for x in c.contacts if x.deleted_at is None)
    assert active == [("Marg", "9000000004"), ("Owner", "9000000002"), ("Staff", "9000000009")]
    # a second push adds nothing
    assert push(client, sync_headers, body([party("T001", phones=phones)]))["phones_added"] == 0


def test_empty_customer_phone_is_filled(client, sync_headers, db):
    cid = add_customer(db, "Test Store", phone="", marg_code="T001")
    push(client, sync_headers, body([party("T001", phones=["9000000005"])]))
    c = get(db, cid)
    assert c.phone == "9000000005" and c.contacts == []


# ---------------------------------------------------------------- open bills and aging
def d(days_ago: int) -> date:
    return AS_OF_D - timedelta(days=days_ago)


def test_open_bills_aging_and_overdue(client, sync_headers, db):
    bills = [
        bill("T001", "B1", d(10), 1000),
        bill("T001", "B2", d(45), 2000),
        bill("T001", "B3", d(75), 500),
        bill("T001", "B4", d(120), 300),
        bill("T001", "CN1", d(5), -400, amount=400),
    ]
    res = push(client, sync_headers, body([party("T001", balance=3400)], open_bills=bills))
    assert res["open_bills"] == 5
    c = db.query(Customer).filter(Customer.marg_code == "T001").one()
    assert (c.aging_0_30, c.aging_31_60, c.aging_61_90, c.aging_90_plus) == (1000, 2000, 500, 300)
    assert c.overdue_amount == 2400  # 2000 + 500 + 300 - 400
    assert c.oldest_due_days == 120
    assert db.query(OpenBill).filter(OpenBill.customer_id == c.id).count() == 5


def test_bucket_and_overdue_boundaries(client, sync_headers, db):
    bills = [bill("T001", f"B{n}", d(n), 1) for n in (30, 31, 60, 61, 90, 91)]
    push(client, sync_headers, body([party("T001", credit_days=30)], open_bills=bills))
    c = db.query(Customer).one()
    assert (c.aging_0_30, c.aging_31_60, c.aging_61_90, c.aging_90_plus) == (1, 2, 2, 1)
    assert c.overdue_amount == 5  # ages 31..91 are > 30 credit days
    assert c.oldest_due_days == 91


def test_overdue_never_negative_and_none_when_nothing_due(client, sync_headers, db):
    bills = [bill("T001", "B1", d(50), 100), bill("T001", "CN", d(3), -500, amount=500),
             bill("T002", "B2", d(5), 800)]
    push(client, sync_headers, body([party("T001"), party("T002")], open_bills=bills))
    a = db.query(Customer).filter(Customer.marg_code == "T001").one()
    b = db.query(Customer).filter(Customer.marg_code == "T002").one()
    assert a.overdue_amount == 0 and a.oldest_due_days == 50
    assert b.overdue_amount == 0 and b.oldest_due_days is None
    assert b.aging_0_30 == 800 and b.aging_90_plus == 0


def test_customer_credit_days_used_for_overdue(client, sync_headers, db):
    push(client, sync_headers, body([party("T001", credit_days=60)],
                                    open_bills=[bill("T001", "B1", d(45), 900)]))
    assert db.query(Customer).one().overdue_amount == 0


def test_full_sync_replaces_open_bills(client, sync_headers, db):
    push(client, sync_headers, body([party("T001")], open_bills=[bill("T001", "B1", d(40), 900)]))
    push(client, sync_headers, body([party("T001")], open_bills=[bill("T001", "B2", d(5), 300)]))
    c = db.query(Customer).one()
    assert [b.bill_no for b in db.query(OpenBill).all()] == ["B2"]
    assert c.overdue_amount == 0 and c.aging_31_60 == 0 and c.aging_0_30 == 300
    # a party with no bills left gets an empty list
    push(client, sync_headers, body([party("T001")]))
    assert db.query(OpenBill).count() == 0


# ---------------------------------------------------------------- receipts
def test_receipts_dedupe_and_last_receipt(client, sync_headers, db):
    rs = [receipt("T001", "2026-12-20", 1500), receipt("T001", "2026-12-26", 800)]
    res = push(client, sync_headers, body([party("T001")], receipts=rs))
    assert res["receipts_added"] == 2
    res = push(client, sync_headers, body([party("T001")], receipts=rs))
    assert res["receipts_added"] == 0
    assert db.query(Receipt).count() == 2
    c = db.query(Customer).one()
    assert c.last_receipt_date == date(2026, 12, 26) and c.last_receipt_amount == 800


def test_receipt_for_linked_customer_missing_from_parties_is_kept(client, sync_headers, db):
    # The payment that cleared the balance comes in the same push that drops the party.
    cid = add_customer(db, "Test Store", marg_code="T001", balance=500)
    res = push(client, sync_headers, body([], receipts=[receipt("T001", "2026-12-26", 500)]))
    assert res["receipts_added"] == 1
    assert get(db, cid).last_receipt_amount == 500


# ---------------------------------------------------------------- promises
def test_promise_kept(client, sync_headers, db):
    cid = add_customer(db, "Test Store", marg_code="T001")
    rid = add_promise(db, cid, date(2026, 12, 20), date(2026, 12, 24))
    res = push(client, sync_headers,
               body([party("T001")], receipts=[receipt("T001", "2026-12-26")]))
    assert res["promises_kept"] == 1 and res["promises_broken"] == 0
    db.expire_all()
    r = db.get(Reminder, rid)
    assert r.promise_status == "kept" and r.promise_checked_at is not None


def test_promise_broken_raises_alert_once(client, sync_headers, db):
    cid = add_customer(db, "Test Store", marg_code="T001")
    rid = add_promise(db, cid, date(2026, 12, 20), date(2026, 12, 24))
    res = push(client, sync_headers, body([party("T001")]))
    assert res["promises_broken"] == 1 and res["alerts_added"] == 1
    db.expire_all()
    assert db.get(Reminder, rid).promise_status == "broken"
    alert = db.query(Alert).one()
    assert alert.kind == "promise_broken" and alert.source_key == f"promise:{rid}"
    assert alert.customer_id == cid
    res = push(client, sync_headers, body([party("T001")]))
    assert res["promises_broken"] == 0 and db.query(Alert).count() == 1


def test_promise_within_grace_stays_pending(client, sync_headers, db):
    cid = add_customer(db, "Test Store", marg_code="T001")
    rid = add_promise(db, cid, date(2026, 12, 20), date(2026, 12, 25))  # 25 + 2 = 27 = as_of
    res = push(client, sync_headers, body([party("T001")]))
    assert res["promises_broken"] == 0
    db.expire_all()
    assert db.get(Reminder, rid).promise_status in (None, "pending")


def test_receipt_before_promise_or_after_window_does_not_count(client, sync_headers, db):
    a = add_customer(db, "A", marg_code="A1")
    b = add_customer(db, "B", marg_code="B1")
    ra = add_promise(db, a, date(2026, 12, 20), date(2026, 12, 23))
    rb = add_promise(db, b, date(2026, 12, 20), date(2026, 12, 23))
    rs = [receipt("A1", "2026-12-19"), receipt("B1", "2026-12-26")]  # window 20..25
    res = push(client, sync_headers, body([party("A1"), party("B1")], receipts=rs))
    assert res["promises_broken"] == 2
    db.expire_all()
    assert db.get(Reminder, ra).promise_status == "broken"
    assert db.get(Reminder, rb).promise_status == "broken"


def test_receipt_on_promise_day_and_last_grace_day_count(client, sync_headers, db):
    a = add_customer(db, "A", marg_code="A1")
    b = add_customer(db, "B", marg_code="B1")
    add_promise(db, a, date(2026, 12, 20), date(2026, 12, 23))
    add_promise(db, b, date(2026, 12, 20), date(2026, 12, 23))
    rs = [receipt("A1", "2026-12-20"), receipt("B1", "2026-12-25")]
    res = push(client, sync_headers, body([party("A1"), party("B1")], receipts=rs))
    assert res["promises_kept"] == 2


def test_only_pending_will_pay_reminders_are_promises(client, sync_headers, db):
    cid = add_customer(db, "Test Store", marg_code="T001")
    old = add_promise(db, cid, date(2026, 12, 1), date(2026, 12, 5), outcome=None)
    other = add_promise(db, cid, date(2026, 12, 1), date(2026, 12, 5), outcome="not_picking")
    kept = add_promise(db, cid, date(2026, 12, 1), date(2026, 12, 5), status="kept")
    res = push(client, sync_headers, body([party("T001")]))
    assert res["promises_broken"] == 0
    db.expire_all()
    assert db.get(Reminder, old).promise_status is None
    assert db.get(Reminder, other).promise_status is None
    assert db.get(Reminder, kept).promise_status == "kept"


def test_partial_sync_does_not_mark_promises_broken(client, sync_headers, db):
    cid = add_customer(db, "Test Store", marg_code="T001")
    rid = add_promise(db, cid, date(2026, 12, 20), date(2026, 12, 24))
    res = push(client, sync_headers, body([], full=False))
    assert res["promises_broken"] == 0
    db.expire_all()
    assert db.get(Reminder, rid).promise_status in (None, "pending")


def test_unlinked_customer_promise_is_never_broken(client, sync_headers, db):
    # No marg_code: its payments can't reach the app, so no false "broken" alert.
    cid = add_customer(db, "Typed by hand")
    rid = add_promise(db, cid, date(2026, 12, 1), date(2026, 12, 5))
    res = push(client, sync_headers, body([]))
    assert res["promises_broken"] == 0 and res["alerts_added"] == 0
    db.expire_all()
    assert db.get(Reminder, rid).promise_status in (None, "pending")


def test_partial_sync_replaces_bills_only_for_customers_sent(client, sync_headers, db):
    push(client, sync_headers, body(
        [party("A1", name="A"), party("B1", name="B")],
        open_bills=[bill("A1", "A-1", d(40), 100), bill("B1", "B-1", d(40), 200)],
    ))
    res = push(client, sync_headers, body([], full=False, open_bills=[bill("A1", "A-2", d(5), 50)]))
    assert res["open_bills"] == 1 and res["soft_deleted"] == 0
    assert sorted(b.bill_no for b in db.query(OpenBill).all()) == ["A-2", "B-1"]
    a = db.query(Customer).filter(Customer.marg_code == "A1").one()
    b = db.query(Customer).filter(Customer.marg_code == "B1").one()
    assert a.overdue_amount == 0 and a.aging_0_30 == 50
    assert b.overdue_amount == 200


def test_duplicate_party_code_is_a_warning(client, sync_headers, db):
    res = push(client, sync_headers, body([party("T001"), party("T001", balance=5)]))
    assert res["created"] == 1
    assert db.query(Customer).one().balance == 1000
    assert any("twice" in w for w in res["warnings"])


# ---------------------------------------------------------------- sales and holds
def test_sales_become_timeline_events_once(client, sync_headers, db):
    sales = [{"code": "T001", "bill_no": "S1", "bill_date": "2026-12-26", "amount": 1200}]
    res = push(client, sync_headers, body([party("T001")], sales=sales))
    assert res["events_added"] == 1
    ev = db.query(TimelineEvent).one()
    assert ev.kind == "sale" and ev.source_key == "sale:T001:S1"
    assert push(client, sync_headers, body([party("T001")], sales=sales))["events_added"] == 0
    assert db.query(Alert).count() == 0  # not on hold


def test_held_customer_billed_alert_uses_ist_hold_date(client, sync_headers, db):
    # 24 Dec 20:00 UTC = 25 Dec 01:30 IST: bills from 25 Dec on alert, 24 Dec does not.
    add_customer(db, "Test Store", marg_code="T001", on_hold=1, hold_reason="test",
                 hold_set_at=datetime(2026, 12, 24, 20, 0, tzinfo=UTC))
    sales = [
        {"code": "T001", "bill_no": "S1", "bill_date": "2026-12-24", "amount": 100},
        {"code": "T001", "bill_no": "S2", "bill_date": "2026-12-25", "amount": 2500},
    ]
    res = push(client, sync_headers, body([party("T001")], sales=sales))
    assert res["alerts_added"] == 1
    alert = db.query(Alert).one()
    assert alert.kind == "held_customer_billed" and alert.source_key == "hold:T001:S2"
    assert "S2" in alert.message and "2,500" in alert.message and "25 Dec" in alert.message
    res = push(client, sync_headers, body([party("T001")], sales=sales))
    assert res["alerts_added"] == 0 and db.query(Alert).count() == 1


def test_unknown_sale_code_is_a_warning(client, sync_headers, db):
    sales = [{"code": "NOPE", "bill_no": "S1", "bill_date": "2026-12-26", "amount": 1}]
    res = push(client, sync_headers, body([], sales=sales, full=False))
    assert res["events_added"] == 0 and res["warnings"]


# ---------------------------------------------------------------- events
def ev(phone, kind, summary, key, ts):
    return {"phone": phone, "ts": ts, "kind": kind, "summary": summary, "source_key": key}


def test_events_matched_by_phone(client, sync_headers, db):
    a = add_customer(db, "A", phone="+91-90000-00011")
    b = add_customer(db, "B")
    db.add(Contact(customer_id=b, contact_name="x", phone="09000000022"))
    db.add(Contact(customer_id=b, contact_name="y", phone="9000000033",
                   deleted_at=datetime.now(UTC)))
    db.commit()
    ts = "2026-12-26T10:15:00+05:30"
    events = [
        ev("9000000011", "whatsapp_in", "hello", "e1", ts),
        ev("9000000022", "missed_call", "Missed call", "e2", ts),
        ev("9000000033", "whatsapp_out", "x", "e3", ts),
        ev("9000000099", "whatsapp_in", "x", "e4", ts),
    ]
    res = push(client, sync_headers, body([], events=events, full=False))
    assert res["events_added"] == 2
    assert any("2" in w and "event" in w.lower() for w in res["warnings"])
    rows = {e.source_key: e for e in db.query(TimelineEvent).all()}
    assert rows["e1"].customer_id == a and rows["e1"].kind == "whatsapp_in"
    assert rows["e2"].customer_id == b
    assert rows["e1"].ts.replace(tzinfo=None) == datetime(2026, 12, 26, 4, 45)  # stored as UTC
    assert push(client, sync_headers, body([], events=events, full=False))["events_added"] == 0


def test_event_matches_phone_added_in_same_push(client, sync_headers, db):
    events = [{"phone": "9000000044", "ts": "2026-12-26T10:00:00+05:30", "kind": "whatsapp_in",
               "summary": "hi", "source_key": "e1"}]
    res = push(client, sync_headers, body([party("T001", phones=["9000000044"])], events=events))
    assert res["events_added"] == 1


# ---------------------------------------------------------------- full sync soft-delete
def test_full_sync_soft_deletes_missing_and_paid_up(client, sync_headers, db):
    missing = add_customer(db, "Missing", marg_code="M1")
    paid = add_customer(db, "Paid", marg_code="P1")
    unlinked = add_customer(db, "Typed by hand")
    keep = add_customer(db, "Keep", marg_code="K1")
    res = push(client, sync_headers, body([party("K1"), party("P1", balance=0.4)]))
    assert res["soft_deleted"] == 2
    m, p = get(db, missing), get(db, paid)
    assert m.deleted_at is not None and m.deleted_reason == "sync_not_in_marg"
    assert p.deleted_at is not None and p.deleted_reason == "sync_paid_up"
    assert get(db, unlinked).deleted_at is None
    assert get(db, keep).deleted_at is None
    # back in Marg next time -> restored
    res = push(client, sync_headers, body([party("K1"), party("M1"), party("P1")]))
    assert res["restored"] == 2
    assert get(db, missing).deleted_at is None and get(db, missing).deleted_reason is None


def test_full_sync_keeps_protected_customers(client, sync_headers, db):
    esc = add_customer(db, "Esc", marg_code="E1")
    dis = add_customer(db, "Dis", marg_code="D1")
    hold = add_customer(db, "Hold", marg_code="H1", on_hold=1)
    prom = add_customer(db, "Prom", marg_code="R1")
    closed = add_customer(db, "Closed", marg_code="C1")
    db.add(Escalation(customer_id=esc, reason="test", status="open"))
    db.add(Dispute(customer_id=dis, kind="other", status="open"))
    db.add(Escalation(customer_id=closed, reason="test", status="handled"))
    db.commit()
    add_promise(db, prom, date(2026, 12, 26), date(2026, 12, 31))  # still pending
    res = push(client, sync_headers, body([]))
    assert res["soft_deleted"] == 1
    for cid in (esc, dis, hold, prom):
        assert get(db, cid).deleted_at is None
    assert get(db, closed).deleted_at is not None
    assert sum("Kept" in w for w in res["warnings"]) == 4


def test_partial_sync_does_not_soft_delete(client, sync_headers, db):
    cid = add_customer(db, "Linked", marg_code="L1")
    res = push(client, sync_headers, body([party("L2", balance=0)], full=False))
    assert res["soft_deleted"] == 0
    assert get(db, cid).deleted_at is None


def test_safety_stop_when_push_would_remove_most_customers(client, sync_headers, db):
    for n in range(30):
        add_customer(db, f"Store {n}", marg_code=f"S{n}")
    res = push(client, sync_headers, body([party("S0")]))
    assert res["soft_deleted"] == 0
    assert any("Safety" in w for w in res["warnings"])
    assert db.query(Customer).filter(Customer.deleted_at.isnot(None)).count() == 0


# ---------------------------------------------------------------- runs, status, failures
def test_sync_status_and_runs(client, sync_headers, employee, admin):
    assert employee.get("/api/sync/status").json() is None
    push(client, sync_headers, body([party("T001")]))
    st = employee.get("/api/sync/status").json()
    assert st["export_label"] == "2026-12-27" and st["finished_at"]
    assert employee.get("/api/sync/runs").status_code == 403
    runs = admin.get("/api/sync/runs").json()
    assert len(runs) == 1 and runs[0]["ok"] is True and runs[0]["stats"]["created"] == 1


def test_sync_status_needs_login(client):
    assert client.get("/api/sync/status").status_code == 401


def test_failed_sync_is_rolled_back_and_recorded(client, sync_headers, db, monkeypatch, admin):
    from app.routers import sync as sync_router

    def boom(*a, **k):
        raise RuntimeError("test failure")

    monkeypatch.setattr(sync_router, "_soft_delete_phase", boom)
    r = client.post("/api/sync/marg", json=body([party("T001")]), headers=sync_headers)
    assert r.status_code == 500
    assert db.query(Customer).count() == 0  # rolled back
    run = db.query(SyncRun).one()
    assert not run.ok and "test failure" in run.error
    assert client.get("/api/sync/status").status_code == 401
    assert admin.get("/api/sync/status").json() is None  # no successful run yet


def test_customer_delete_and_restore_set_reason(employee, db):
    cid = employee.post("/api/customers", json={"name": "Test Store"}).json()["id"]
    assert employee.delete(f"/api/customers/{cid}").status_code == 204
    assert get(db, cid).deleted_reason == "manual"
    assert employee.post(f"/api/customers/{cid}/restore").status_code == 200
    assert get(db, cid).deleted_reason is None


# ---------------------------------------------------------------- scale
def test_large_push_uses_few_queries(client, sync_headers, db):
    """No per-row lookups. (On SQLite the ORM inserts new customers one row at a time,
    as it can't batch INSERT..RETURNING there; those cheap in-process inserts aren't counted.)"""
    for n in range(0, 400):
        db.add(Customer(name=f"Store {n}", phone="", marg_code=f"C{n}"))
    db.commit()
    parties = [party(f"C{n}", name=f"Store {n}", phones=[f"9{n:09d}", f"8{n:09d}"])
               for n in range(800)]
    bills = [bill(f"C{n}", f"B{n}-{k}", d(k * 20), 100) for n in range(800) for k in range(4)]
    receipts = [receipt(f"C{n}", "2026-12-20", 50 + n, key=f"r{n}") for n in range(800)]
    events = [{"phone": f"9{n:09d}", "ts": "2026-12-26T10:00:00+05:30", "kind": "whatsapp_in",
               "summary": "hi", "source_key": f"e{n}"} for n in range(800)]
    stmts = []

    def on_exec(_conn, _cur, statement, *_a, **_k):
        if not statement.lstrip().upper().startswith("INSERT"):
            stmts.append(statement)

    event.listen(engine, "before_cursor_execute", on_exec)
    try:
        res = push(client, sync_headers,
                   body(parties, open_bills=bills, receipts=receipts, events=events))
    finally:
        event.remove(engine, "before_cursor_execute", on_exec)
    assert res["created"] == 400 and res["updated"] == 400
    assert res["open_bills"] == 3200 and res["receipts_added"] == 800
    assert res["phones_added"] == 1600 and res["events_added"] == 800
    assert len(stmts) < 60, len(stmts)
