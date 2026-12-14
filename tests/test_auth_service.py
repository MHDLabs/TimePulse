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


@pytest.mark.asyncio
async def test_login_is_bound_to_the_requesting_users_telegram_identity(monkeypatch):
    from types import SimpleNamespace

    import timepulse.auth_service as auth_module

    class FakeDatabase:
        async def get_user_by_id(self, user_id):
            assert user_id == 42
            return {"id": 42, "telegram_user_id": 987654321, "status": "active"}

        async def create_pending_account(self, user_id):
            assert user_id == 42
            return "account-42"

        async def create_challenge(self, user_id, account_id, token_hash, ttl):
            assert (user_id, account_id, ttl) == (42, "account-42", 300)
            return "challenge-42", "expires"

    class FakeClient:
        def __init__(self, session, api_id, api_hash):
            self.connected = False

        async def connect(self):
            self.connected = True

        async def send_code_request(self, phone):
            assert phone == "+989121234567"
            return SimpleNamespace(phone_code_hash="phone-code-hash")

    monkeypatch.setattr(auth_module, "TelegramClient", FakeClient)
    settings = SimpleNamespace(
        api_id=12345,
        api_hash="a" * 32,
        auth_link_ttl=300,
        public_base_url="https://timepulse.example",
    )
    service = auth_module.AuthenticationService(
        settings, FakeDatabase(), cipher=None, clients=None, bot=None
    )

    challenge_id, link = await service.begin_login(
        user_id=42,
        contact_user_id=987654321,
        phone="+989121234567",
        chat_id=42,
    )

    pending = service._pending[challenge_id]
    assert challenge_id == "challenge-42"
    assert pending.expected_telegram_user_id == 987654321
    assert pending.user_id == 42
    assert link.startswith("https://timepulse.example/auth#token=")


@pytest.mark.asyncio
async def test_login_rejects_a_contact_owned_by_another_telegram_user():
    from types import SimpleNamespace

    import timepulse.auth_service as auth_module

    class FakeDatabase:
        async def get_user_by_id(self, user_id):
            return {"id": 42, "telegram_user_id": 987654321, "status": "active"}

        async def create_pending_account(self, user_id):
            raise AssertionError("A mismatched contact must be rejected before account creation")

    settings = SimpleNamespace(owner_telegram_id=111222333)
    service = auth_module.AuthenticationService(
        settings, FakeDatabase(), cipher=None, clients=None, bot=None
    )

    with pytest.raises(auth_module.AuthenticationError, match="مخاطب شخصی"):
        await service.begin_login(
            user_id=42,
            contact_user_id=111222333,
            phone="+989121234567",
            chat_id=42,
        )
