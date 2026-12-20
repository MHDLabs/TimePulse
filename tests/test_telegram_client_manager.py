"""Regression tests for active-client and revocation-only isolation."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytest.importorskip("telethon")

from timepulse.telegram_client import TelegramClientManager


class FakeDatabase:
    def __init__(self, account: dict) -> None:
        self.account = account
        self.revoked = False
        self.revocation_pending = False

    async def get_account_by_id(self, _account_id: str) -> dict:
        return self.account

    async def get_account(self, _user_id: int) -> dict:
        return self.account

    async def mark_account_revoked(self, _user_id: int, _account_id: str) -> None:
        self.revoked = True
        self.account["status"] = "revoked"
        self.account["session_ciphertext"] = None

    async def mark_revocation_pending(self, _user_id: int, _account_id: str) -> None:
        self.revocation_pending = True
        self.account["status"] = "revocation_pending"


class FakeClient:
    def __init__(self, logout_result: bool = False) -> None:
        self.logout_result = logout_result
        self.disconnected = False

    def is_connected(self) -> bool:
        return True

    async def is_user_authorized(self) -> bool:
        return True

    async def log_out(self) -> bool:
        return self.logout_result

    async def disconnect(self) -> None:
        self.disconnected = True


class FakeCipher:
    def decrypt(self, *_args) -> str:
        return "session"


def account(status: str = "revocation_pending") -> dict:
    return {
        "id": "account-1",
        "user_id": 9,
        "telegram_user_id": 123456,
        "status": status,
        "session_ciphertext": "encrypted-session",
    }


@pytest.mark.asyncio
async def test_revocation_pending_client_is_never_returned_to_services() -> None:
    db = FakeDatabase(account())
    manager = TelegramClientManager(db, FakeCipher(), 1, "api-hash")
    revoke_client = FakeClient(logout_result=False)
    manager._revocation_clients["account-1"] = revoke_client

    assert await manager.ensure_connected("account-1") is None
    assert manager.get("account-1") is None
    assert "account-1" not in manager._clients
    assert manager._revocation_clients["account-1"] is revoke_client


@pytest.mark.asyncio
async def test_failed_remote_logout_keeps_session_in_revocation_pool_only() -> None:
    db = FakeDatabase(account())
    manager = TelegramClientManager(db, FakeCipher(), 1, "api-hash")
    revoke_client = FakeClient(logout_result=False)

    with pytest.raises(RuntimeError, match="did not confirm"):
        await manager._revoke_account(db.account, revoke_client)

    assert manager.get("account-1") is None
    assert "account-1" not in manager._clients
    assert manager._revocation_clients["account-1"] is revoke_client
    assert db.revocation_pending is True


@pytest.mark.asyncio
async def test_confirmed_remote_logout_erases_local_session_record() -> None:
    db = FakeDatabase(account())
    manager = TelegramClientManager(db, FakeCipher(), 1, "api-hash")
    revoke_client = FakeClient(logout_result=True)

    await manager._revoke_account(db.account, revoke_client)

    assert db.revoked is True
    assert manager.get("account-1") is None
    assert "account-1" not in manager._revocation_clients
    assert revoke_client.disconnected is True



@pytest.mark.asyncio
async def test_suspending_user_disconnects_cached_client_without_revoking_session():
    db = FakeDatabase(account(status="active"))
    manager = TelegramClientManager(db, FakeCipher(), 1, "api-hash")
    client = FakeClient()
    manager._clients["account-1"] = client

    await manager.disconnect_user(9)

    assert manager.get("account-1") is None
    assert client.disconnected is True
    assert db.account["status"] == "active"
    assert db.account["session_ciphertext"] == "encrypted-session"
