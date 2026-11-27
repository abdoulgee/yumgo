"""Timezone helpers.

SQLite does not store timezone offsets, so datetimes read back from the
database are naive even though everything is written as UTC. `as_utc` puts the
tzinfo back before any comparison — without it, comparing a stored value to
`datetime.now(timezone.utc)` raises.
"""

from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
