"""Validated environment configuration."""

from __future__ import annotations

import base64
import binascii
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit


class ConfigurationError(ValueError):
    """Raised when required deployment configuration is missing or unsafe."""


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigurationError(f"Missing required environment variable: {name}")
    return value


def _integer(name: str, default: int, minimum: int = 1, maximum: int | None = None) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer") from exc
    if value < minimum:
        raise ConfigurationError(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise ConfigurationError(f"{name} must be <= {maximum}")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str = field(repr=False)
    owner_telegram_id: int
    api_id: int
    api_hash: str = field(repr=False)
    session_encryption_key: bytes = field(repr=False)
    session_encryption_key_id: str
    public_base_url: str
    public_host: str
    database_path: Path
    server_port: int
    auth_link_ttl: int
    auth_max_attempts: int
    log_level: str

    @classmethod
    def from_env(cls) -> "Settings":
        bot_token = _required("BOT_TOKEN")
        if not re.fullmatch(r"[0-9]{6,}:[A-Za-z0-9_-]{20,}", bot_token):
            raise ConfigurationError("BOT_TOKEN has an invalid format")

        _required("OWNER_TELEGRAM_ID")
        _required("API_ID")
        owner_id = _integer("OWNER_TELEGRAM_ID", 0, maximum=9_223_372_036_854_775_807)
        api_id = _integer("API_ID", 0, maximum=2_147_483_647)

        api_hash = _required("API_HASH")
        if not re.fullmatch(r"[0-9a-fA-F]{32}", api_hash):
            raise ConfigurationError("API_HASH must contain exactly 32 hexadecimal characters")

        key_text = _required("SESSION_ENCRYPTION_KEY")
        try:
            key = base64.b64decode(key_text.encode("ascii"), altchars=b"-_", validate=True)
        except (binascii.Error, UnicodeEncodeError) as exc:
            raise ConfigurationError("SESSION_ENCRYPTION_KEY must be valid URL-safe base64") from exc
        if base64.urlsafe_b64encode(key).decode("ascii") != key_text:
            raise ConfigurationError("SESSION_ENCRYPTION_KEY must use canonical padded URL-safe base64")
        if len(key) != 32:
            raise ConfigurationError("SESSION_ENCRYPTION_KEY must decode to exactly 32 bytes")

        key_id = _required("SESSION_ENCRYPTION_KEY_ID")
        if len(key_id) > 64 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for c in key_id):
            raise ConfigurationError("SESSION_ENCRYPTION_KEY_ID contains unsupported characters")

        raw_base_url = _required("PUBLIC_BASE_URL").rstrip("/")
        parsed = urlsplit(raw_base_url)
        if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ConfigurationError("PUBLIC_BASE_URL must be an absolute HTTPS URL without credentials")
        if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise ConfigurationError("PUBLIC_BASE_URL must contain only scheme and hostname")
        try:
            public_port = parsed.port
        except ValueError as exc:
            raise ConfigurationError("PUBLIC_BASE_URL contains an invalid port") from exc
        if public_port not in (None, 443):
            raise ConfigurationError("PUBLIC_BASE_URL must use the standard HTTPS port")
        host = parsed.hostname.encode("idna").decode("ascii").lower()
        display_host = f"[{host}]" if ":" in host else host
        base_url = f"https://{display_host}"

        db_raw = os.getenv("DATABASE_PATH", "data/timepulse.sqlite3").strip()
        if not db_raw:
            raise ConfigurationError("DATABASE_PATH must not be empty")
        db_path = Path(db_raw).expanduser()
        if not db_path.is_absolute():
            db_path = Path.cwd() / db_path

        level = os.getenv("LOG_LEVEL", "INFO").strip().upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ConfigurationError("LOG_LEVEL is not a valid logging level")

        return cls(
            bot_token=bot_token,
            owner_telegram_id=owner_id,
            api_id=api_id,
            api_hash=api_hash,
            session_encryption_key=key,
            session_encryption_key_id=key_id,
            public_base_url=base_url,
            public_host=host,
            database_path=db_path,
            server_port=_integer("SERVER_PORT", 8000, maximum=65535),
            auth_link_ttl=_integer("AUTH_LINK_TTL", 300, 60, 1800),
            auth_max_attempts=_integer("AUTH_MAX_ATTEMPTS", 5, 1, 20),
            log_level=level,
        )
