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



@pytest.mark.asyncio
async def test_browser_state_reports_only_the_current_login_step():
    import time
    from types import SimpleNamespace

    from timepulse.auth_service import PendingLogin
    from timepulse.security import token_hash

    class FakeDatabase:
        async def get_challenge_by_browser_hash(self, browser_hash):
            assert browser_hash == token_hash("browser-cookie")
            return {"id": "challenge-1"}

    pending = PendingLogin(
        challenge_id="challenge-1",
        user_id=42,
        account_id="account-42",
        contact_user_id=987654321,
        expected_telegram_user_id=987654321,
        phone="+989121234567",
        phone_code_hash="phone-code-hash",
        client=object(),
        expires_at=time.time() + 300,
    )
    service = AuthenticationService(
        SimpleNamespace(auth_max_attempts=5),
        FakeDatabase(),
        cipher=None,
        clients=None,
        bot=None,
    )
    service._pending[pending.challenge_id] = pending

    assert await service.browser_state("browser-cookie") == "code"

    pending.stage = "password"
    assert await service.browser_state("browser-cookie") == "password"

    pending.stage = "finishing"
    assert await service.browser_state("browser-cookie") == "finishing"


@pytest.mark.asyncio
async def test_expired_browser_state_is_not_resumed():
    import time
    from types import SimpleNamespace

    from timepulse.auth_service import PendingLogin
    from timepulse.security import token_hash

    class FakeDatabase:
        async def get_challenge_by_browser_hash(self, browser_hash):
            assert browser_hash == token_hash("expired-cookie")
            return {"id": "challenge-expired"}

    pending = PendingLogin(
        challenge_id="challenge-expired",
        user_id=42,
        account_id="account-42",
        contact_user_id=987654321,
        expected_telegram_user_id=987654321,
        phone="+989121234567",
        phone_code_hash="phone-code-hash",
        client=object(),
        expires_at=time.time() - 1,
    )
    service = AuthenticationService(
        SimpleNamespace(auth_max_attempts=5),
        FakeDatabase(),
        cipher=None,
        clients=None,
        bot=None,
    )
    service._pending[pending.challenge_id] = pending

    assert await service.browser_state("expired-cookie") is None


@pytest.mark.asyncio
async def test_submit_code_moves_to_password_step_when_telegram_requires_2fa(monkeypatch):
    import time
    from types import SimpleNamespace

    import timepulse.auth_service as auth_module
    from timepulse.auth_service import PendingLogin
    from timepulse.security import token_hash

    class PasswordRequired(Exception):
        pass

    class FakeDatabase:
        async def get_challenge_by_browser_hash(self, browser_hash):
            assert browser_hash == token_hash("browser-cookie")
            return {"id": "challenge-2fa"}

    class FakeClient:
        def __init__(self):
            self.sign_in_calls = []

        async def sign_in(self, **kwargs):
            self.sign_in_calls.append(kwargs)
            raise PasswordRequired()

    monkeypatch.setattr(auth_module, "SessionPasswordNeededError", PasswordRequired)
    client = FakeClient()
    pending = PendingLogin(
        challenge_id="challenge-2fa",
        user_id=42,
        account_id="account-42",
        contact_user_id=987654321,
        expected_telegram_user_id=987654321,
        phone="+989121234567",
        phone_code_hash="phone-code-hash",
        client=client,
        expires_at=time.time() + 300,
    )
    service = AuthenticationService(
        SimpleNamespace(auth_max_attempts=5),
        FakeDatabase(),
        cipher=None,
        clients=None,
        bot=None,
    )
    service._pending[pending.challenge_id] = pending

    state, detail = await service.submit_code("browser-cookie", "1234")

    assert (state, detail) == ("password_required", None)
    assert pending.stage == "password"
    assert pending.auth_attempt_in_progress is False
    assert client.sign_in_calls == [
        {
            "phone": "+989121234567",
            "code": "1234",
            "phone_code_hash": "phone-code-hash",
        }
    ]


@pytest.mark.asyncio
async def test_invalid_code_is_rejected_before_contacting_telegram():
    import time
    from types import SimpleNamespace

    from timepulse.auth_service import PendingLogin
    from timepulse.security import token_hash

    class FakeDatabase:
        async def get_challenge_by_browser_hash(self, browser_hash):
            assert browser_hash == token_hash("browser-cookie")
            return {"id": "challenge-code"}

    class FakeClient:
        called = False

        async def sign_in(self, **kwargs):
            self.called = True

    client = FakeClient()
    pending = PendingLogin(
        challenge_id="challenge-code",
        user_id=42,
        account_id="account-42",
        contact_user_id=987654321,
        expected_telegram_user_id=987654321,
        phone="+989121234567",
        phone_code_hash="phone-code-hash",
        client=client,
        expires_at=time.time() + 300,
    )
    service = AuthenticationService(
        SimpleNamespace(auth_max_attempts=5),
        FakeDatabase(),
        cipher=None,
        clients=None,
        bot=None,
    )
    service._pending[pending.challenge_id] = pending

    with pytest.raises(AuthenticationError, match="۴ تا ۸ رقم"):
        await service.submit_code("browser-cookie", "12ab")

    assert client.called is False
