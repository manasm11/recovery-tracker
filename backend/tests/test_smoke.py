def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_customer_has_v2_fields(employee):
    r = employee.post("/api/customers", json={"name": "TEST MEDICAL", "phone": "9999999999"})
    assert r.status_code == 201, r.text
    body = r.json()
    for key in ("marg_code", "overdue_amount", "on_hold", "escalation_open", "assigned_to"):
        assert key in body
    detail = employee.get(f"/api/customers/{body['id']}").json()
    assert detail["escalation_open"] is False
    assert detail["on_hold"] is False


def test_admin_login(admin):
    assert admin.get("/api/auth/me").json()["role"] == "admin"
