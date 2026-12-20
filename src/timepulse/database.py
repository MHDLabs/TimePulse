"""SQLite persistence with explicit ownership boundaries and migrations."""

from __future__ import annotations

import asyncio
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator

import aiosqlite

LOGGER = logging.getLogger(__name__)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DatabaseError(RuntimeError):
    """Raised when persisted state violates an application invariant."""


class RegistrationClosedError(DatabaseError):
    """Raised when public member registration is disabled."""

    def __init__(self) -> None:
        super().__init__("ثبت‌نام کاربران جدید در حال حاضر بسته است.")


class MemberLimitReachedError(DatabaseError):
    """Raised when the configured member capacity has been reached."""

    def __init__(self) -> None:
        super().__init__("ظرفیت ثبت‌نام TimePulse تکمیل شده است.")


class Database:
    """Single-connection SQLite adapter for the single-process deployment."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.connection: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    async def open(self) -> None:
        parent_existed = self.path.parent.exists()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not parent_existed:
            try:
                os.chmod(self.path.parent, 0o700)
            except OSError:
                LOGGER.warning("Could not restrict newly created database directory permissions")
        self.connection = await aiosqlite.connect(self.path, timeout=10)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            LOGGER.warning("Could not restrict database file permissions")
        self.connection.row_factory = aiosqlite.Row
        await self.connection.execute("PRAGMA foreign_keys = ON")
        await self.connection.execute("PRAGMA journal_mode = WAL")
        try:
            await self.connection.execute("PRAGMA synchronous = FULL")
            await self.connection.execute("PRAGMA busy_timeout = 10000")
            await self.connection.execute("PRAGMA wal_autocheckpoint = 1000")
            await self.connection.execute("PRAGMA trusted_schema = OFF")
            await self.connection.commit()
            await self._run_migrations()
            await self.cleanup_interrupted_auth()
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        if self.connection is not None:
            connection = self.connection
            try:
                await connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                await connection.close()
                self.connection = None

    def _conn(self) -> aiosqlite.Connection:
        if self.connection is None:
            raise DatabaseError("Database is not open")
        return self.connection

    async def _run_migrations(self) -> None:
        conn = self._conn()
        await conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        await conn.commit()
        cursor = await conn.execute("SELECT COALESCE(MAX(version), 0) AS version FROM schema_migrations")
        row = await cursor.fetchone()
        current = int(row["version"])
        migrations_dir = Path(__file__).resolve().parents[2] / "migrations"
        for migration_file in sorted(migrations_dir.glob("[0-9]*.sql")):
            version = int(migration_file.name.split("_", 1)[0])
            if version <= current:
                continue
            sql = migration_file.read_text(encoding="utf-8")
            # executescript starts the explicit transaction included in the script.
            # Record the migration in that same transaction so DDL and version never diverge.
            try:
                await conn.executescript("BEGIN IMMEDIATE;\n" + sql)
                await conn.execute(
                    "INSERT INTO schema_migrations(version, name, applied_at) VALUES (?, ?, ?)",
                    (version, migration_file.stem, utc_now()),
                )
                await conn.commit()
            except BaseException:
                await conn.rollback()
                raise
            LOGGER.info("Applied database migration %s", migration_file.name)

    async def fetch_one(self, sql: str, parameters: tuple = ()) -> dict[str, Any] | None:
        async with self._lock:
            cursor = await self._conn().execute(sql, parameters)
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def fetch_all(self, sql: str, parameters: tuple = ()) -> list[dict[str, Any]]:
        async with self._lock:
            cursor = await self._conn().execute(sql, parameters)
            return [dict(row) for row in await cursor.fetchall()]

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        async with self._lock:
            conn = self._conn()
            await conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                await conn.rollback()
                raise
            else:
                try:
                    await conn.commit()
                except BaseException:
                    await conn.rollback()
                    raise

    async def bootstrap_owner(self, telegram_user_id: int) -> int:
        now = utc_now()
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "SELECT id, role, status FROM users WHERE telegram_user_id = ?",
                (telegram_user_id,),
            )
            row = await cursor.fetchone()
            if row:
                if row["role"] != "owner" or row["status"] != "active":
                    raise DatabaseError("Configured owner conflicts with existing user state")
                return int(row["id"])

            cursor = await conn.execute("SELECT COUNT(*) AS total FROM users")
            total = int((await cursor.fetchone())["total"])
            if total:
                raise DatabaseError(
                    "Database already belongs to a different owner; refusing implicit owner replacement"
                )
            cursor = await conn.execute(
                "INSERT INTO users(telegram_user_id, role, status, created_at, updated_at) "
                "VALUES (?, 'owner', 'active', ?, ?)",
                (telegram_user_id, now, now),
            )
            return int(cursor.lastrowid)

    async def get_or_create_user(self, telegram_user_id: int, owner_telegram_id: int) -> int:
        """Register a member atomically while enforcing owner-controlled admission."""
        if telegram_user_id <= 0:
            raise DatabaseError("Invalid Telegram user ID")
        role = "owner" if telegram_user_id == owner_telegram_id else "member"
        now = utc_now()
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "SELECT id, role, status FROM users WHERE telegram_user_id = ?",
                (telegram_user_id,),
            )
            row = await cursor.fetchone()
            if row:
                if row["status"] != "active":
                    raise DatabaseError("User is not active")
                if row["role"] != role:
                    raise DatabaseError("Telegram user role conflicts with configured owner")
                return int(row["id"])

            if role == "member":
                cursor = await conn.execute(
                    "SELECT registration_enabled, max_members FROM platform_settings WHERE id = 1"
                )
                settings = await cursor.fetchone()
                if not settings or not settings["registration_enabled"]:
                    raise RegistrationClosedError()
                if settings["max_members"] is not None:
                    cursor = await conn.execute(
                        "SELECT COUNT(*) AS total FROM users "
                        "WHERE role = 'member' AND status != 'deleted'"
                    )
                    total = int((await cursor.fetchone())["total"])
                    if total >= int(settings["max_members"]):
                        raise MemberLimitReachedError()

            cursor = await conn.execute(
                "INSERT INTO users(telegram_user_id, role, status, created_at, updated_at) "
                "VALUES (?, ?, 'active', ?, ?)",
                (telegram_user_id, role, now, now),
            )
            return int(cursor.lastrowid)

    async def get_platform_settings(self) -> dict[str, Any]:
        row = await self.fetch_one(
            "SELECT registration_enabled, max_members, updated_at "
            "FROM platform_settings WHERE id = 1"
        )
        if row is None:
            raise DatabaseError("Platform settings row is missing")
        row["registration_enabled"] = bool(row["registration_enabled"])
        return row

    async def set_registration_enabled(self, enabled: bool) -> None:
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be a boolean")
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "UPDATE platform_settings SET registration_enabled = ?, updated_at = ? WHERE id = 1",
                (int(enabled), utc_now()),
            )
            if cursor.rowcount != 1:
                raise DatabaseError("Platform settings row is missing")

    async def set_member_limit(self, limit: int | None) -> None:
        if limit is not None and (isinstance(limit, bool) or not 1 <= limit <= 100000):
            raise ValueError("member limit must be between 1 and 100000, or None")
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "UPDATE platform_settings SET max_members = ?, updated_at = ? WHERE id = 1",
                (limit, utc_now()),
            )
            if cursor.rowcount != 1:
                raise DatabaseError("Platform settings row is missing")

    async def count_members(self) -> int:
        row = await self.fetch_one(
            "SELECT COUNT(*) AS total FROM users "
            "WHERE role = 'member' AND status != 'deleted'"
        )
        return int(row["total"] if row else 0)

    async def list_managed_users(self, limit: int = 8, offset: int = 0) -> list[dict[str, Any]]:
        if not 1 <= limit <= 50 or offset < 0:
            raise ValueError("Invalid user-list pagination")
        return await self.fetch_all(
            "SELECT u.id, u.telegram_user_id, u.role, u.status, u.created_at, "
            "(SELECT a.status FROM telegram_accounts a WHERE a.user_id = u.id "
            "AND a.status != 'revoked' ORDER BY a.created_at DESC LIMIT 1) AS account_status, "
            "(SELECT s.enabled FROM service_instances s WHERE s.user_id = u.id "
            "ORDER BY s.created_at DESC LIMIT 1) AS service_enabled "
            "FROM users u WHERE u.status != 'deleted' "
            "ORDER BY CASE WHEN u.role = 'owner' THEN 0 ELSE 1 END, u.created_at DESC, u.id DESC "
            "LIMIT ? OFFSET ?",
            (limit, offset),
        )

    async def get_managed_user(self, user_id: int) -> dict[str, Any] | None:
        return await self.fetch_one(
            "SELECT u.id, u.telegram_user_id, u.role, u.status, u.created_at, u.updated_at, "
            "(SELECT a.status FROM telegram_accounts a WHERE a.user_id = u.id "
            "AND a.status != 'revoked' ORDER BY a.created_at DESC LIMIT 1) AS account_status, "
            "(SELECT s.enabled FROM service_instances s WHERE s.user_id = u.id "
            "ORDER BY s.created_at DESC LIMIT 1) AS service_enabled, "
            "(SELECT s.last_success_at FROM service_instances s WHERE s.user_id = u.id "
            "ORDER BY s.created_at DESC LIMIT 1) AS last_success_at "
            "FROM users u WHERE u.id = ? AND u.status != 'deleted'",
            (user_id,),
        )

    async def set_managed_user_status(self, user_id: int, status: str) -> bool:
        if status not in {"active", "suspended"}:
            raise ValueError("Managed member status must be active or suspended")
        now = utc_now()
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "UPDATE users SET status = ?, updated_at = ? "
                "WHERE id = ? AND role = 'member' AND status != 'deleted'",
                (status, now, user_id),
            )
            if cursor.rowcount != 1:
                return False
            if status == "suspended":
                await conn.execute(
                    "UPDATE service_instances SET enabled = 0, status = 'paused', "
                    "next_run_at = NULL, updated_at = ? WHERE user_id = ?",
                    (now, user_id),
                )
                await conn.execute(
                    "UPDATE auth_challenges SET status = 'cancelled' "
                    "WHERE user_id = ? AND status = 'pending'",
                    (user_id,),
                )
            return True

    async def get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        return await self.fetch_one(
            "SELECT * FROM users WHERE id = ?",
            (user_id,),
        )

    async def get_user_by_telegram_id(self, telegram_user_id: int) -> dict[str, Any] | None:
        return await self.fetch_one(
            "SELECT * FROM users WHERE telegram_user_id = ? AND status = 'active'",
            (telegram_user_id,),
        )

    async def create_pending_account(self, user_id: int) -> str:
        account_id = str(uuid.uuid4())
        now = utc_now()
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "SELECT id, status FROM telegram_accounts WHERE user_id = ? "
                "AND status IN ('pending_auth', 'active', 'reauth_required', 'revocation_pending') "
                "ORDER BY created_at DESC LIMIT 1",
                (user_id,),
            )
            existing = await cursor.fetchone()
            if existing and existing["status"] in {"pending_auth", "active", "revocation_pending"}:
                raise DatabaseError("An account is already connected or being authenticated")
            if existing and existing["status"] == "reauth_required":
                # Preserve the existing account row and service configuration while
                # re-authentication is in progress. Failed attempts must not cascade-delete it.
                account_id = str(existing["id"])
                # Keep any previous encrypted session until a verified replacement
                # is stored; clearing it here would destroy the only revocation
                # handle if re-authentication is abandoned.
                await conn.execute(
                    "UPDATE telegram_accounts SET updated_at = ? "
                    "WHERE id = ? AND user_id = ? AND status = 'reauth_required'",
                    (now, account_id, user_id),
                )
            else:
                await conn.execute(
                    "INSERT INTO telegram_accounts(id, user_id, status, created_at, updated_at) "
                    "VALUES (?, ?, 'pending_auth', ?, ?)",
                    (account_id, user_id, now, now),
                )
        return account_id

    async def delete_pending_account(self, user_id: int, account_id: str) -> None:
        async with self.transaction() as conn:
            await conn.execute(
                "DELETE FROM telegram_accounts WHERE id = ? AND user_id = ? AND status = 'pending_auth'",
                (account_id, user_id),
            )

    async def get_account(self, user_id: int) -> dict[str, Any] | None:
        return await self.fetch_one(
            "SELECT * FROM telegram_accounts WHERE user_id = ? AND status != 'revoked' "
            "ORDER BY created_at DESC LIMIT 1",
            (user_id,),
        )

    async def get_active_accounts(self) -> list[dict[str, Any]]:
        return await self.fetch_all(
            "SELECT a.* FROM telegram_accounts a JOIN users u ON u.id = a.user_id "
            "WHERE a.status = 'active' AND a.session_ciphertext IS NOT NULL AND u.status = 'active'"
        )

    async def get_revocation_pending_accounts(self) -> list[dict[str, Any]]:
        return await self.fetch_all(
            "SELECT * FROM telegram_accounts WHERE status = 'revocation_pending' "
            "AND session_ciphertext IS NOT NULL"
        )

    async def get_account_by_id(self, account_id: str) -> dict[str, Any] | None:
        return await self.fetch_one(
            "SELECT a.*, u.status AS user_status FROM telegram_accounts a "
            "JOIN users u ON u.id = a.user_id "
            "WHERE a.id = ? AND a.status != 'revoked'",
            (account_id,),
        )

    async def store_auth_recovery_session(
        self,
        user_id: int,
        account_id: str,
        expected_telegram_user_id: int,
        ciphertext: str,
        key_id: str,
    ) -> None:
        """Persist an authenticated-but-unverified session only as pending revocation.

        If the process stops after Telegram accepts the login, startup can restore this
        encrypted session and revoke it instead of leaving an orphaned remote session.
        """
        now = utc_now()
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "UPDATE telegram_accounts SET telegram_user_id = ?, status = 'revocation_pending', "
                "session_ciphertext = ?, session_key_id = ?, session_format_version = 1, updated_at = ? "
                "WHERE id = ? AND user_id = ? AND (status IN ('pending_auth', 'reauth_required') OR "
                "(status = 'revocation_pending' AND telegram_user_id = ? AND session_key_id = ?))",
                (expected_telegram_user_id, ciphertext, key_id, now, account_id, user_id,
                 expected_telegram_user_id, key_id),
            )
            if cursor.rowcount != 1:
                raise DatabaseError("Pending account disappeared before recovery session was stored")
            await conn.execute(
                "UPDATE service_instances SET enabled = 0, status = 'paused', next_run_at = NULL, updated_at = ? "
                "WHERE account_id = ? AND user_id = ?",
                (now, account_id, user_id),
            )

    async def complete_authentication(
        self,
        user_id: int,
        account_id: str,
        challenge_id: str,
        telegram_user_id: int,
        ciphertext: str,
        key_id: str,
    ) -> None:
        """Promote a verified recovery session and complete its challenge atomically."""
        now = utc_now()
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "UPDATE telegram_accounts SET telegram_user_id = ?, status = 'active', "
                "session_ciphertext = ?, session_key_id = ?, session_format_version = 1, "
                "updated_at = ?, last_connected_at = ? "
                "WHERE id = ? AND user_id = ? AND status = 'revocation_pending' "
                "AND session_ciphertext = ? AND session_key_id = ? "
                "AND EXISTS (SELECT 1 FROM users WHERE id = ? AND status = 'active')",
                (telegram_user_id, ciphertext, key_id, now, now, account_id, user_id, ciphertext, key_id, user_id),
            )
            if cursor.rowcount != 1:
                raise DatabaseError("Pending account disappeared before authentication completed")
            cursor = await conn.execute(
                "UPDATE auth_challenges SET status = 'completed', completed_at = ? "
                "WHERE id = ? AND user_id = ? AND account_id = ? AND status = 'pending'",
                (now, challenge_id, user_id, account_id),
            )
            if cursor.rowcount != 1:
                raise DatabaseError("Authentication challenge is no longer active")
            await conn.execute(
                "INSERT OR IGNORE INTO service_instances "
                "(id, user_id, account_id, service_key, enabled, status, config_json, created_at, updated_at) "
                "VALUES (?, ?, ?, 'last_name_clock', 0, 'stopped', '{}', ?, ?)",
                (str(uuid.uuid4()), user_id, account_id, now, now),
            )

    async def mark_account_reauth_required(self, account_id: str) -> None:
        now = utc_now()
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "UPDATE telegram_accounts SET status = 'reauth_required', updated_at = ? "
                "WHERE id = ? AND status = 'active'",
                (now, account_id),
            )
            if cursor.rowcount:
                await conn.execute(
                    "UPDATE service_instances SET enabled = 0, status = 'paused', next_run_at = NULL, updated_at = ? "
                    "WHERE account_id = ?",
                    (now, account_id),
                )

    async def mark_revocation_pending(self, user_id: int, account_id: str) -> None:
        async with self.transaction() as conn:
            await conn.execute(
                "UPDATE telegram_accounts SET status = 'revocation_pending', updated_at = ? "
                "WHERE id = ? AND user_id = ? "
                "AND status IN ('active', 'reauth_required', 'revocation_pending')",
                (utc_now(), account_id, user_id),
            )
            await conn.execute(
                "UPDATE service_instances SET enabled = 0, status = 'paused', next_run_at = NULL, updated_at = ? "
                "WHERE account_id = ? AND user_id = ?",
                (utc_now(), account_id, user_id),
            )

    async def mark_account_revoked(self, user_id: int, account_id: str) -> None:
        async with self.transaction() as conn:
            await conn.execute(
                "UPDATE telegram_accounts SET status = 'revoked', telegram_user_id = NULL, session_ciphertext = NULL, "
                "session_key_id = NULL, session_format_version = NULL, updated_at = ? "
                "WHERE id = ? AND user_id = ? AND status = 'revocation_pending'",
                (utc_now(), account_id, user_id),
            )
            await conn.execute(
                "UPDATE service_instances SET enabled = 0, status = 'stopped', next_run_at = NULL, updated_at = ? "
                "WHERE account_id = ? AND user_id = ?",
                (utc_now(), account_id, user_id),
            )

    async def create_challenge(
        self, user_id: int, account_id: str, token_hash: str, ttl_seconds: int
    ) -> tuple[str, str]:
        challenge_id = str(uuid.uuid4())
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="seconds")
        expires = (now_dt.timestamp() + ttl_seconds)
        expires_at = datetime.fromtimestamp(expires, timezone.utc).isoformat(timespec="seconds")
        async with self.transaction() as conn:
            await conn.execute(
                "INSERT INTO auth_challenges "
                "(id, user_id, account_id, token_hash, status, attempt_count, created_at, expires_at) "
                "VALUES (?, ?, ?, ?, 'pending', 0, ?, ?)",
                (challenge_id, user_id, account_id, token_hash, now, expires_at),
            )
        return challenge_id, expires_at

    async def redeem_challenge(self, token_hash: str, browser_hash: str) -> dict[str, Any] | None:
        now = utc_now()
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "SELECT c.* FROM auth_challenges c JOIN users u ON u.id = c.user_id "
                "WHERE c.token_hash = ? AND c.status = 'pending' "
                "AND c.browser_session_hash IS NULL AND c.expires_at > ? AND u.status = 'active'",
                (token_hash, now),
            )
            row = await cursor.fetchone()
            if not row:
                return None
            await conn.execute(
                "UPDATE auth_challenges SET browser_session_hash = ?, redeemed_at = ? "
                "WHERE id = ? AND status = 'pending' AND browser_session_hash IS NULL",
                (browser_hash, now, row["id"]),
            )
            return dict(row)

    async def get_challenge_by_browser_hash(self, browser_hash: str) -> dict[str, Any] | None:
        now = utc_now()
        return await self.fetch_one(
            "SELECT c.* FROM auth_challenges c JOIN users u ON u.id = c.user_id "
            "WHERE c.browser_session_hash = ? AND c.status = 'pending' "
            "AND c.expires_at > ? AND u.status = 'active'",
            (browser_hash, now),
        )

    async def increment_challenge_attempt(self, challenge_id: str, max_attempts: int) -> int:
        async with self.transaction() as conn:
            await conn.execute(
                "UPDATE auth_challenges SET attempt_count = attempt_count + 1 WHERE id = ? AND status = 'pending'",
                (challenge_id,),
            )
            cursor = await conn.execute(
                "SELECT attempt_count FROM auth_challenges WHERE id = ?", (challenge_id,)
            )
            row = await cursor.fetchone()
            count = int(row["attempt_count"]) if row else max_attempts
            if count >= max_attempts:
                await conn.execute(
                    "UPDATE auth_challenges SET status = 'failed' "
                    "WHERE id = ? AND status = 'pending'",
                    (challenge_id,),
                )
            return count

    async def complete_challenge(self, challenge_id: str) -> None:
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "UPDATE auth_challenges SET status = 'completed', completed_at = ? "
                "WHERE id = ? AND status = 'pending'",
                (utc_now(), challenge_id),
            )
            if cursor.rowcount != 1:
                raise DatabaseError("Authentication challenge is no longer active")

    async def cancel_challenge(self, challenge_id: str, status: str = "cancelled") -> None:
        if status not in {"cancelled", "expired", "failed"}:
            raise ValueError("Invalid terminal challenge status")
        async with self.transaction() as conn:
            await conn.execute(
                "UPDATE auth_challenges SET status = ? WHERE id = ? AND status = 'pending'",
                (status, challenge_id),
            )

    async def cleanup_interrupted_auth(self) -> None:
        """Invalidate non-resumable login flows after every process restart."""
        async with self.transaction() as conn:
            await conn.execute(
                "UPDATE auth_challenges SET status = 'cancelled' WHERE status = 'pending'"
            )
            await conn.execute(
                "DELETE FROM telegram_accounts WHERE status = 'pending_auth' "
                "AND session_ciphertext IS NULL"
            )

    async def set_service_enabled(self, user_id: int, enabled: bool) -> bool:
        now = utc_now()
        async with self.transaction() as conn:
            cursor = await conn.execute(
                "UPDATE service_instances SET enabled = ?, status = ?, next_run_at = ?, "
                "last_error_code = NULL, updated_at = ? "
                "WHERE user_id = ? AND service_key = 'last_name_clock' "
                "AND account_id IN (SELECT id FROM telegram_accounts WHERE user_id = ? AND status = 'active')",
                (int(enabled), "running" if enabled else "stopped", now if enabled else None, now, user_id, user_id),
            )
            return cursor.rowcount > 0

    async def is_service_enabled(self, user_id: int, service_id: str) -> bool:
        row = await self.fetch_one(
            "SELECT s.enabled FROM service_instances s JOIN users u "
            "ON u.id = s.user_id AND u.status = 'active' "
            "WHERE s.id = ? AND s.user_id = ?",
            (service_id, user_id),
        )
        return bool(row and row["enabled"])

    async def get_service_state(self, user_id: int) -> dict[str, Any] | None:
        return await self.fetch_one(
            "SELECT s.*, a.status AS account_status, a.telegram_user_id "
            "FROM service_instances s JOIN telegram_accounts a "
            "ON a.id = s.account_id AND a.user_id = s.user_id "
            "WHERE s.user_id = ? AND s.service_key = 'last_name_clock' "
            "ORDER BY s.created_at DESC LIMIT 1",
            (user_id,),
        )

    async def get_due_services(self, now: str) -> list[dict[str, Any]]:
        return await self.fetch_all(
            "SELECT s.*, a.telegram_user_id "
            "FROM service_instances s JOIN telegram_accounts a "
            "ON a.id = s.account_id AND a.user_id = s.user_id "
            "JOIN users u ON u.id = s.user_id AND u.status = 'active' "
            "WHERE s.enabled = 1 AND a.status = 'active' "
            "AND (s.next_run_at IS NULL OR s.next_run_at <= ?)",
            (now,),
        )

    async def mark_service_result(
        self,
        user_id: int,
        service_id: str,
        success: bool,
        next_run_at: str | None,
        error_code: str | None = None,
    ) -> None:
        now = utc_now()
        async with self.transaction() as conn:
            if success:
                await conn.execute(
                    "UPDATE service_instances SET last_run_at = ?, last_success_at = ?, "
                    "next_run_at = CASE WHEN enabled = 1 THEN ? ELSE NULL END, "
                    "last_error_code = NULL, status = CASE WHEN enabled = 1 THEN 'running' ELSE 'stopped' END, "
                    "updated_at = ? WHERE id = ? AND user_id = ?",
                    (now, now, next_run_at, now, service_id, user_id),
                )
            else:
                await conn.execute(
                    "UPDATE service_instances SET last_run_at = ?, "
                    "next_run_at = CASE WHEN enabled = 1 THEN ? ELSE NULL END, "
                    "last_error_code = ?, "
                    "status = CASE WHEN enabled = 1 THEN 'error' ELSE 'stopped' END, "
                    "updated_at = ? WHERE id = ? AND user_id = ?",
                    (now, next_run_at, error_code or "operation_failed", now, service_id, user_id),
                )

    async def backup_to(self, destination: Path) -> None:
        """Create a consistent SQLite backup using the online backup API."""
        if self.connection is None:
            raise DatabaseError("Database is not open")
        parent_existed = destination.parent.exists()
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not parent_existed:
            try:
                os.chmod(destination.parent, 0o700)
            except OSError:
                LOGGER.warning("Could not restrict newly created backup directory permissions")
        async with self._lock:
            async with aiosqlite.connect(destination) as target:
                await self.connection.backup(target)
        try:
            os.chmod(destination, 0o600)
        except OSError:
            LOGGER.warning("Could not restrict SQLite backup file permissions")
