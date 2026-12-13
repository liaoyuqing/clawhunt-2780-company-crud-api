"""UTC clock helpers.

Timestamps are stored as naive UTC datetimes so SQLite and PostgreSQL return
identical values for round-tripping through the optimistic lock field.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta


def utcnow() -> datetime:
    """Current UTC time without tzinfo."""

    return datetime.now(UTC).replace(tzinfo=None)


def normalize_utc(value: datetime) -> datetime:
    """Normalize an incoming datetime to naive UTC before comparison."""

    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def next_stamp(previous: datetime | None) -> datetime:
    """Return a timestamp strictly greater than the previous one."""

    now = utcnow()
    if previous is not None and now <= previous:
        return previous + timedelta(microseconds=1)
    return now

