"""Schema-level regression tests that use only Python's standard SQLite driver."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"


def create_schema() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA trusted_schema = OFF")
    for migration in sorted(MIGRATIONS_DIR.glob("[0-9]*.sql")):
        connection.executescript(
            "BEGIN IMMEDIATE;\n" + migration.read_text(encoding="utf-8")
        )
        connection.commit()
    return connection


def add_user(connection: sqlite3.Connection, telegram_id: int, role: str) -> int:
    cursor = connection.execute(
        "INSERT INTO users(telegram_user_id, role, status, created_at, updated_at) "
        "VALUES (?, ?, 'active', 'now', 'now')",
        (telegram_id, role),
    )
    return int(cursor.lastrowid)


def test_schema_supports_multiple_users_and_isolates_account_ownership() -> None:
    connection = create_schema()
    owner_id = add_user(connection, 111, "owner")
    member_id = add_user(connection, 222, "member")
    connection.execute(
        "INSERT INTO telegram_accounts(id,user_id,status,created_at,updated_at) "
        "VALUES ('owner-account',?,'pending_auth','now','now')",
        (owner_id,),
    )
    connection.execute(
        "INSERT INTO telegram_accounts(id,user_id,status,created_at,updated_at) "
        "VALUES ('member-account',?,'pending_auth','now','now')",
        (member_id,),
    )
    connection.execute(
        "INSERT INTO service_instances(id,user_id,account_id,service_key,status,config_json,created_at,updated_at) "
        "VALUES ('owner-service',?,'owner-account','last_name_clock','stopped','{}','now','now')",
        (owner_id,),
    )
    connection.execute(
        "INSERT INTO service_instances(id,user_id,account_id,service_key,status,config_json,created_at,updated_at) "
        "VALUES ('member-service',?,'member-account','last_name_clock','stopped','{}','now','now')",
        (member_id,),
    )
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO service_instances(id,user_id,account_id,service_key,status,config_json,created_at,updated_at) "
            "VALUES ('cross-tenant',?,'owner-account','bio','stopped','{}','now','now')",
            (member_id,),
        )
    connection.close()


def test_database_enforces_only_one_live_owner() -> None:
    connection = create_schema()
    add_user(connection, 111, "owner")
    with pytest.raises(sqlite3.IntegrityError):
        add_user(connection, 222, "owner")
    connection.close()


def test_pending_auth_challenge_is_unique_per_user_but_not_global() -> None:
    connection = create_schema()
    first_user = add_user(connection, 111, "owner")
    second_user = add_user(connection, 222, "member")
    for account_id, user_id in (("account-a", first_user), ("account-b", second_user)):
        connection.execute(
            "INSERT INTO telegram_accounts(id,user_id,status,created_at,updated_at) "
            "VALUES (?,?,'pending_auth','now','now')",
            (account_id, user_id),
        )
    for challenge_id, account_id, user_id, token in (
        ("challenge-a", "account-a", first_user, "hash-a"),
        ("challenge-b", "account-b", second_user, "hash-b"),
    ):
        connection.execute(
            "INSERT INTO auth_challenges(id,user_id,account_id,token_hash,status,created_at,expires_at) "
            "VALUES (?,?,?,?,'pending','now','9999')",
            (challenge_id, user_id, account_id, token),
        )
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO auth_challenges(id,user_id,account_id,token_hash,status,created_at,expires_at) "
            "VALUES ('duplicate',?,'account-a','hash-c','pending','now','9999')",
            (first_user,),
        )
    connection.close()



def test_platform_settings_migration_defaults_to_open_unlimited_registration() -> None:
    connection = create_schema()
    settings = connection.execute(
        "SELECT registration_enabled, max_members FROM platform_settings WHERE id = 1"
    ).fetchone()

    assert settings["registration_enabled"] == 1
    assert settings["max_members"] is None
    connection.close()


def test_platform_settings_schema_rejects_invalid_capacity_and_multiple_rows() -> None:
    connection = create_schema()
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "UPDATE platform_settings SET max_members = 0 WHERE id = 1"
        )
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO platform_settings(id, registration_enabled, max_members) "
            "VALUES (2, 1, NULL)"
        )
    connection.close()
