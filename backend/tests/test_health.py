from app import main as app_main


def test_health_ok(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"


def test_health_503_when_db_down(client, monkeypatch):
    class Broken:
        def __enter__(self):
            raise RuntimeError("database is locked")

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(app_main, "SessionLocal", lambda: Broken())
    r = client.get("/api/health")
    assert r.status_code == 503
    assert r.json()["status"] == "error"
    assert r.json()["db"] == "RuntimeError"  # type only, no message text on a public endpoint


def test_health_survives_whatsapp_failure(client, monkeypatch):
    def boom():
        raise RuntimeError("x")

    monkeypatch.setattr(app_main.whatsapp, "is_connected", boom)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["whatsapp"] == "unknown"
