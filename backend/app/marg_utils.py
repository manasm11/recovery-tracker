"""Small helpers shared by the Marg sync, insights and Today endpoints."""

import hashlib
import re
from collections.abc import Iterable, Iterator
from datetime import UTC, date, datetime, time
from typing import TypeVar
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
KEY_MAX = 120  # length of the source_key columns
T = TypeVar("T")


def normalise_name(s: str) -> str:
    """Upper-case letters and digits only: how a party name is compared with a customer name."""
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def phone10(raw: str) -> str | None:
    """Last 10 digits of a phone number, or None when it has fewer than 10."""
    digits = re.sub(r"\D", "", raw or "")
    return digits[-10:] if len(digits) >= 10 else None


def phone_keys(raw: str) -> set[str]:
    """10-digit keys of every number in a phone field ("9000000001, 9000000002")."""
    keys = set()
    for part in re.split(r"[,;/]", raw or ""):
        k = phone10(part)
        if k:
            keys.add(k)
    return keys


def fit_key(key: str, limit: int = KEY_MAX) -> str:
    """A dedupe key that fits the column: long keys keep a prefix plus a hash of the whole."""
    if len(key) <= limit:
        return key
    digest = hashlib.sha1(key.encode()).hexdigest()
    return f"{key[: limit - len(digest) - 1]}#{digest}"


def as_utc(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes for timezone-aware columns; they are UTC."""
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def ist_date(dt: datetime) -> date:
    return as_utc(dt).astimezone(IST).date()


def ist_midnight(d: date, hour: int = 0) -> datetime:
    """A local date as a UTC datetime at the given IST hour."""
    return datetime.combine(d, time(hour), tzinfo=IST).astimezone(UTC)


def chunked(items: Iterable[T], size: int = 500) -> Iterator[list[T]]:
    batch: list[T] = []
    for item in items:
        batch.append(item)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def format_inr(amount: float | None) -> str:
    """Indian digit grouping without the symbol: 125000 -> "1,25,000", 99.5 -> "99.50"."""
    if amount is None:
        return "0"
    negative = amount < 0
    paise_total = round(abs(amount) * 100)
    rupees, paise = divmod(paise_total, 100)
    s = str(rupees)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join([*groups, tail])
    if paise:
        s = f"{s}.{paise:02d}"
    return f"-{s}" if negative else s


def format_day(d: date) -> str:
    """"25 Dec 2026"."""
    return d.strftime("%d %b %Y")
