import base64

import pytest

from timepulse.config import ConfigurationError, Settings


def set_valid_environment(monkeypatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "123456:abcdefghijklmnopqrstuvwxyzABCDEFGHIJK")
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "123456789")
    monkeypatch.setenv("API_ID", "12345")
    monkeypatch.setenv("API_HASH", "a" * 32)
    monkeypatch.setenv("SESSION_ENCRYPTION_KEY", base64.urlsafe_b64encode(b"k" * 32).decode())
    monkeypatch.setenv("SESSION_ENCRYPTION_KEY_ID", "test-key")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://timepulse.example")
    monkeypatch.setenv("DATABASE_PATH", "data/test.sqlite3")
    monkeypatch.setenv("SERVER_PORT", "8123")


def test_settings_load_valid_environment(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    settings = Settings.from_env()
    assert settings.owner_telegram_id == 123456789
    assert settings.server_port == 8123
    assert settings.public_host == "timepulse.example"
    assert len(settings.session_encryption_key) == 32


def test_settings_reject_non_https_public_url(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://timepulse.example")
    with pytest.raises(ConfigurationError):
        Settings.from_env()


def test_settings_reject_invalid_encryption_key(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("SESSION_ENCRYPTION_KEY", base64.urlsafe_b64encode(b"short").decode())
    with pytest.raises(ConfigurationError):
        Settings.from_env()


def test_settings_reject_malformed_bot_token(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("BOT_TOKEN", "not-a-valid-token")
    with pytest.raises(ConfigurationError):
        Settings.from_env()


def test_settings_reject_malformed_api_hash(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("API_HASH", "z" * 32)
    with pytest.raises(ConfigurationError):
        Settings.from_env()


def test_settings_reject_server_port_out_of_range(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("SERVER_PORT", "65536")
    with pytest.raises(ConfigurationError):
        Settings.from_env()


def test_public_base_url_is_canonicalized(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("PUBLIC_BASE_URL", "HTTPS://TimePulse.Example:443/")
    settings = Settings.from_env()
    assert settings.public_base_url == "https://timepulse.example"
    assert settings.public_host == "timepulse.example"


def test_settings_reject_nonstandard_public_https_port(monkeypatch) -> None:
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://timepulse.example:8443")
    with pytest.raises(ConfigurationError):
        Settings.from_env()
