"""Phone-number normalization regression tests for Telegram contact payloads."""

import pytest

from timepulse.auth_service import AuthenticationError, AuthenticationService


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+989121234567", "+989121234567"),
        ("989121234567", "+989121234567"),
        ("00989121234567", "+989121234567"),
        ("+98 912 123 4567", "+989121234567"),
        ("+98-912-123-4567", "+989121234567"),
        ("+۹۸۹۱۲۱۲۳۴۵۶۷", "+989121234567"),
        ("+٩٨٩١٢١٢٣٤٥٦٧", "+989121234567"),
        ("＋۹۸ ۹۱۲‑۱۲۳‑۴۵۶۷", "+989121234567"),
        ("+98\u200e912\u200f1234567", "+989121234567"),
    ],
)
def test_normalize_phone_accepts_common_telegram_contact_formats(raw, expected):
    assert AuthenticationService.normalize_phone(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "+",
        "+0989121234567",
        "+98912",
        "+9891212345678901",
        "tel:+989121234567",
        "+98+9121234567",
    ],
)
def test_normalize_phone_rejects_invalid_international_numbers(raw):
    with pytest.raises(AuthenticationError):
        AuthenticationService.normalize_phone(raw)
