"""Create the database tables and seed initial user accounts."""

import logging

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import User
from app.security import hash_password

logger = logging.getLogger(__name__)

_MIGRATIONS: list[tuple[str, str, str]] = [
    ("customers", "deleted_at", "ALTER TABLE customers ADD COLUMN deleted_at DATETIME"),
    ("customers", "balance", "ALTER TABLE customers ADD COLUMN balance FLOAT"),
    ("reminders", "deleted_at", "ALTER TABLE reminders ADD COLUMN deleted_at DATETIME"),
    ("contacts", "deleted_at", "ALTER TABLE contacts ADD COLUMN deleted_at DATETIME"),
    ("customers", "monopoly_flag", "ALTER TABLE customers ADD COLUMN monopoly_flag INTEGER NOT NULL DEFAULT 0"),
    # v2 (2026-12-30): Marg sync, aging, escalation, holds, cheques, outcomes, targets
    ("users", "daily_target", "ALTER TABLE users ADD COLUMN daily_target INTEGER"),
    ("customers", "deleted_reason", "ALTER TABLE customers ADD COLUMN deleted_reason VARCHAR(30)"),
    ("customers", "marg_code", "ALTER TABLE customers ADD COLUMN marg_code VARCHAR(20)"),
    ("customers", "area", "ALTER TABLE customers ADD COLUMN area VARCHAR(100)"),
    ("customers", "marg_synced_at", "ALTER TABLE customers ADD COLUMN marg_synced_at DATETIME"),
    ("customers", "credit_days", "ALTER TABLE customers ADD COLUMN credit_days INTEGER"),
    ("customers", "overdue_amount", "ALTER TABLE customers ADD COLUMN overdue_amount FLOAT"),
    ("customers", "oldest_due_days", "ALTER TABLE customers ADD COLUMN oldest_due_days INTEGER"),
    ("customers", "aging_0_30", "ALTER TABLE customers ADD COLUMN aging_0_30 FLOAT"),
    ("customers", "aging_31_60", "ALTER TABLE customers ADD COLUMN aging_31_60 FLOAT"),
    ("customers", "aging_61_90", "ALTER TABLE customers ADD COLUMN aging_61_90 FLOAT"),
    ("customers", "aging_90_plus", "ALTER TABLE customers ADD COLUMN aging_90_plus FLOAT"),
    ("customers", "last_receipt_date", "ALTER TABLE customers ADD COLUMN last_receipt_date DATE"),
    ("customers", "last_receipt_amount", "ALTER TABLE customers ADD COLUMN last_receipt_amount FLOAT"),
    ("customers", "assigned_to", "ALTER TABLE customers ADD COLUMN assigned_to INTEGER REFERENCES users(id)"),
    ("customers", "on_hold", "ALTER TABLE customers ADD COLUMN on_hold INTEGER NOT NULL DEFAULT 0"),
    ("customers", "hold_reason", "ALTER TABLE customers ADD COLUMN hold_reason TEXT"),
    ("customers", "hold_set_at", "ALTER TABLE customers ADD COLUMN hold_set_at DATETIME"),
    ("customers", "hold_set_by", "ALTER TABLE customers ADD COLUMN hold_set_by INTEGER REFERENCES users(id)"),
    ("reminders", "outcome", "ALTER TABLE reminders ADD COLUMN outcome VARCHAR(30)"),
    ("reminders", "promise_amount", "ALTER TABLE reminders ADD COLUMN promise_amount FLOAT"),
    ("reminders", "promise_status", "ALTER TABLE reminders ADD COLUMN promise_status VARCHAR(10)"),
    ("reminders", "promise_checked_at", "ALTER TABLE reminders ADD COLUMN promise_checked_at DATETIME"),
]


def _run_migrations() -> None:
    insp = inspect(engine)
    for table, column, ddl in _MIGRATIONS:
        if table not in insp.get_table_names():
            continue
        cols = {c["name"] for c in insp.get_columns(table)}
        if column not in cols:
            with engine.begin() as conn:
                conn.execute(text(ddl))
            logger.info("Migration: added column %s.%s", table, column)


_INDEXES: list[str] = [
    "CREATE INDEX IF NOT EXISTS ix_customers_marg_code ON customers (marg_code)",
    "CREATE INDEX IF NOT EXISTS ix_customers_area ON customers (area)",
    "CREATE INDEX IF NOT EXISTS ix_customers_assigned_to ON customers (assigned_to)",
]


def _run_indexes() -> None:
    with engine.begin() as conn:
        for ddl in _INDEXES:
            conn.execute(text(ddl))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _run_migrations()
    _run_indexes()


def seed_users(db: Session) -> None:
    settings = get_settings()
    seeds = [
        (settings.seed_username, settings.seed_password, "employee"),
        (settings.seed_admin_username, settings.seed_admin_password, "admin"),
    ]
    for username, password, role in seeds:
        existing = db.query(User).filter(User.username == username).first()
        if existing is None:
            db.add(
                User(
                    username=username,
                    password_hash=hash_password(password),
                    role=role,
                )
            )
    db.commit()


def main() -> None:
    init_db()
    db = SessionLocal()
    try:
        seed_users(db)
    finally:
        db.close()
    print("Database initialized and users seeded.")


if __name__ == "__main__":
    main()
