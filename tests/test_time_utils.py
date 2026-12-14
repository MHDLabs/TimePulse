from datetime import datetime, timezone

from timepulse.time_utils import current_tehran_last_name, seconds_until_next_minute


def test_tehran_last_name_uses_ascii_24_hour_digits() -> None:
    instant = datetime(2026, 12, 14, 16, 0, tzinfo=timezone.utc)
    assert current_tehran_last_name(instant) == "19:30"
    assert current_tehran_last_name(instant).isascii()


def test_seconds_until_next_minute_is_positive() -> None:
    instant = datetime(2026, 12, 14, 16, 0, 59, 900_000, tzinfo=timezone.utc)
    delay = seconds_until_next_minute(instant)
    assert 0 < delay <= 0.11


def test_naive_datetime_is_treated_as_tehran_wall_time() -> None:
    instant = datetime(2026, 12, 14, 19, 30)
    assert current_tehran_last_name(instant) == "19:30"
    assert 0 < seconds_until_next_minute(instant) <= 60
