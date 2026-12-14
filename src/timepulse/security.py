"""Authenticated encryption and secret-safe logging helpers."""

from __future__ import annotations

import base64
import json
import secrets
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class SessionDecryptionError(ValueError):
    """Raised when a stored session envelope cannot be safely decrypted."""


@dataclass(frozen=True, slots=True)
class SessionCipher:
    key: bytes = field(repr=False)
    key_id: str

    def __post_init__(self) -> None:
        if len(self.key) != 32:
            raise ValueError("AES-256-GCM requires a 32-byte key")

    @staticmethod
    def _aad(owner_id: int, account_id: str) -> bytes:
        return f"timepulse|session|v1|owner:{owner_id}|account:{account_id}".encode()

    def encrypt(self, session: str, owner_id: int, account_id: str) -> str:
        if not session:
            raise ValueError("Refusing to encrypt an empty Telegram session")
        nonce = secrets.token_bytes(12)
        ciphertext = AESGCM(self.key).encrypt(
            nonce, session.encode("utf-8"), self._aad(owner_id, account_id)
        )
        envelope = {
            "version": 1,
            "key_id": self.key_id,
            "nonce": base64.urlsafe_b64encode(nonce).decode("ascii"),
            "ciphertext": base64.urlsafe_b64encode(ciphertext).decode("ascii"),
        }
        return json.dumps(envelope, separators=(",", ":"))

    def decrypt(self, envelope_text: str, owner_id: int, account_id: str) -> str:
        try:
            envelope = json.loads(envelope_text)
            if envelope["version"] != 1 or envelope["key_id"] != self.key_id:
                raise SessionDecryptionError("Unsupported session encryption envelope")
            nonce = base64.urlsafe_b64decode(envelope["nonce"])
            ciphertext = base64.urlsafe_b64decode(envelope["ciphertext"])
            if len(nonce) != 12:
                raise SessionDecryptionError("Invalid session encryption nonce")
            clear = AESGCM(self.key).decrypt(
                nonce, ciphertext, self._aad(owner_id, account_id)
            )
            return clear.decode("utf-8")
        except SessionDecryptionError:
            raise
        except (KeyError, TypeError, ValueError, UnicodeDecodeError, InvalidTag) as exc:
            raise SessionDecryptionError("Stored Telegram session failed authentication") from exc


def new_token() -> str:
    """Create a 256-bit URL-safe bearer token."""
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """Hash a bearer token before it is persisted."""
    import hashlib

    return hashlib.sha256(token.encode("utf-8")).hexdigest()
