import json

import pytest

from timepulse.security import SessionCipher, SessionDecryptionError, new_token, token_hash


def test_session_cipher_round_trip_and_context_binding() -> None:
    cipher = SessionCipher(b"x" * 32, "test-key")
    envelope = cipher.encrypt("1AbCdEfSession", 10, "account-a")
    assert cipher.decrypt(envelope, 10, "account-a") == "1AbCdEfSession"
    with pytest.raises(SessionDecryptionError):
        cipher.decrypt(envelope, 11, "account-a")
    with pytest.raises(SessionDecryptionError):
        cipher.decrypt(envelope, 10, "account-b")


def test_session_cipher_detects_tampering() -> None:
    cipher = SessionCipher(b"y" * 32, "test-key")
    envelope = json.loads(cipher.encrypt("sensitive-session", 1, "account"))
    envelope["ciphertext"] = envelope["ciphertext"][:-4] + "AAAA"
    with pytest.raises(SessionDecryptionError):
        cipher.decrypt(json.dumps(envelope), 1, "account")


def test_tokens_have_high_entropy_and_are_hashed() -> None:
    token = new_token()
    assert len(token) >= 40
    assert token_hash(token) != token
    assert token_hash(token) == token_hash(token)
