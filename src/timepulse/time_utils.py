"""Tehran time formatting helpers."""

from datetime import datetime
from zoneinfo import ZoneInfo

TEHRAN_TZ = ZoneInfo("Asia/Tehran")


def current_tehran_last_name(now: datetime | None = None) -> str:
    """Return the current Tehran wall-clock time as an ASCII HH:MM string."""
    current = now.astimezone(TEHRAN_TZ) if now and now.tzinfo else (
        now.replace(tzinfo=TEHRAN_TZ) if now else datetime.now(TEHRAN_TZ)
    )
    return f"{current.hour:02d}:{current.minute:02d}"


def seconds_until_next_minute(now: datetime | None = None) -> float:
    """Return a positive delay until the next minute boundary in Tehran time."""
    if now is None:
        current = datetime.now(TEHRAN_TZ)
    elif now.tzinfo is None:
        current = now.replace(tzinfo=TEHRAN_TZ)
    else:
        current = now.astimezone(TEHRAN_TZ)
    return max(0.05, 60.0 - current.second - current.microsecond / 1_000_000)
