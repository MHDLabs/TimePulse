"""Regression tests for the documentation-reconciliation audit fixes."""

import base64

import pytest

from timepulse.config import ConfigurationError, Settings
from timepulse.database import Database


def set_valid_environment(monkeypatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "123456:abcdefghijklmnopqrstuvwxyzABCDEFGHIJK")
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "123456789")
    monkeypatch.setenv("API_ID", "12345")
    monkeypatch.setenv("API_HASH", "a" * 32)
    monkeypatch.setenv("SESSION_ENCRYPTION_KEY", base64.urlsafe_b64encode(b"k" * 32).decode())
    monkeypatch.setenv("SESSION_ENCRYPTION_KEY_ID", "test-key")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://timepulse.example")


def test_missing_owner_id_reports_missing_variable(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    monkeypatch.delenv("OWNER_TELEGRAM_ID")
    with pytest.raises(ConfigurationError, match="Missing required"):
        Settings.from_env()


def test_empty_database_path_is_rejected(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("DATABASE_PATH", "  ")
    with pytest.raises(ConfigurationError, match="DATABASE_PATH"):
        Settings.from_env()


def test_ipv6_public_base_url_keeps_brackets(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://[2001:db8::1]")
    settings = Settings.from_env()
    assert settings.public_base_url == "https://[2001:db8::1]"
    assert settings.public_host == "2001:db8::1"


def test_secrets_are_not_in_settings_repr(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    text = repr(Settings.from_env())
    assert "abcdefghijklmnopqrstuvwxyz" not in text
    assert "a" * 32 not in text


@pytest.fixture
async def database(tmp_path):
    db = Database(tmp_path / "timepulse.sqlite3")
    await db.open()
    yield db
    await db.close()


@pytest.mark.asyncio
async def test_pending_account_cannot_be_marked_revocation_pending(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    account_id = await database.create_pending_account(owner_id)
    await database.mark_revocation_pending(owner_id, account_id)
    account = await database.get_account(owner_id)
    assert account["status"] == "pending_auth"


@pytest.mark.asyncio
async def test_completed_challenge_is_not_flipped_to_failed(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    account_id = await database.create_pending_account(owner_id)
    challenge_id, _ = await database.create_challenge(owner_id, account_id, "hash", 300)
    await database.store_auth_recovery_session(owner_id, account_id, 111222333, "ct", "k")
    await database.complete_authentication(
        owner_id, account_id, challenge_id, 111222333, "ct", "k"
    )
    await database.increment_challenge_attempt(challenge_id, 1)
    row = await database.fetch_one(
        "SELECT status FROM auth_challenges WHERE id = ?", (challenge_id,)
    )
    assert row["status"] == "completed"
