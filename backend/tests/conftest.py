"""Shared test fixtures: a fresh SQLite DB per test and logged-in clients.

Each test gets its own temp DB file (DATABASE_URL is set before the app is
imported). WhatsApp's background client is replaced by a no-op.
"""

import os
import tempfile

_tmpdir = tempfile.mkdtemp(prefix="rt-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdir}/test.db"
os.environ["JWT_SECRET"] = "test-secret-0123456789abcdef0123456789abcdef"
os.environ["SEED_PASSWORD"] = "emp-pass"
os.environ["SEED_ADMIN_PASSWORD"] = "admin-pass"
os.environ["SYNC_TOKEN"] = "test-sync-token"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import whatsapp  # noqa: E402

whatsapp.start = lambda: None  # never start the real WhatsApp client in tests

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import init_db, seed_users  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    init_db()
    db = SessionLocal()
    try:
        seed_users(db)
    finally:
        db.close()
    yield


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _login(client: TestClient, username: str, password: str) -> TestClient:
    r = client.post("/api/auth/login", data={"username": username, "password": password})
    assert r.status_code == 200, r.text
    client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return client


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def employee(client):
    """Client logged in as the seeded employee ("employee" / role employee)."""
    return _login(client, "employee", "emp-pass")


@pytest.fixture
def admin():
    """Separate client logged in as the seeded admin ("admin" / role admin)."""
    with TestClient(app) as c:
        yield _login(c, "admin", "admin-pass")


@pytest.fixture
def sync_headers():
    return {"X-Sync-Token": "test-sync-token"}
