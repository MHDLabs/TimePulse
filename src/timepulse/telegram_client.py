"""Lifecycle manager for persistent, encrypted Telethon sessions.

Active clients and sessions awaiting remote revocation are deliberately held in
separate pools. A revocation-pending session must never be usable by services.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from telethon import TelegramClient
from telethon.sessions import StringSession

from timepulse.database import Database
from timepulse.security import SessionCipher, SessionDecryptionError

LOGGER = logging.getLogger(__name__)


class AccountRevocationPendingError(RuntimeError):
    """The account is disabled while remote Telegram logout awaits confirmation."""


class TelegramClientManager:
    def __init__(self, database: Database, cipher: SessionCipher, api_id: int, api_hash: str) -> None:
        self.database = database
        self.cipher = cipher
        self.api_id = api_id
        self.api_hash = api_hash
        self._clients: dict[str, TelegramClient] = {}
        self._revocation_clients: dict[str, TelegramClient] = {}
        self._account_locks: dict[str, asyncio.Lock] = {}

    @asynccontextmanager
    async def operation(self, account_id: str) -> AsyncIterator[None]:
        """Serialize profile changes, logout, and revocation retries per account."""
        lock = self._account_locks.setdefault(account_id, asyncio.Lock())
        async with lock:
            yield

    async def restore(self) -> None:
        """Restore verified active accounts and retry revocation-only records."""
        accounts = await self.database.get_active_accounts()
        accounts.extend(await self.database.get_revocation_pending_accounts())
        for account in accounts:
            account_id = str(account["id"])
            if account["status"] == "revocation_pending":
                try:
                    await self._revoke_account(account, None)
                except Exception as exc:
                    LOGGER.warning(
                        "Pending Telegram revocation will be retried (%s)", type(exc).__name__
                    )
                continue

            user_id = int(account["user_id"])
            client: TelegramClient | None = None
            try:
                session = self.cipher.decrypt(
                    str(account["session_ciphertext"]), user_id, account_id
                )
                client = TelegramClient(StringSession(session), self.api_id, self.api_hash)
                await client.connect()
                if not await client.is_user_authorized():
                    await self.close_temporary(client)
                    await self.database.mark_account_reauth_required(account_id)
                    LOGGER.warning("Stored Telegram account requires re-authentication")
                    continue

                me = await client.get_me()
                if me is None or int(me.id) != int(account["telegram_user_id"]):
                    await self.database.mark_revocation_pending(user_id, account_id)
                    try:
                        await self._revoke_account(account, client)
                    except Exception as exc:
                        LOGGER.error(
                            "Stored Telegram identity mismatch; remote revocation is pending (%s)",
                            type(exc).__name__,
                        )
                    continue

                self._clients[account_id] = client
                LOGGER.info("Restored Telegram account %s", account_id)
            except SessionDecryptionError:
                if account["status"] == "active":
                    await self.database.mark_account_reauth_required(account_id)
                LOGGER.error("Unable to decrypt a stored Telegram session")
            except Exception as exc:
                if client is not None:
                    await self.close_temporary(client)
                # A connection failure is not proof that a remote session was revoked.
                LOGGER.warning(
                    "Unable to restore Telegram account %s (%s)", account_id, type(exc).__name__
                )

    def get(self, account_id: str) -> TelegramClient | None:
        """Return an active, identity-verified client only."""
        return self._clients.get(account_id)

    def add(self, account_id: str, client: TelegramClient) -> None:
        """Cache a client only after the authentication service has verified its identity."""
        replaced = [
            old
            for old in (
                self._clients.get(account_id),
                self._revocation_clients.pop(account_id, None),
            )
            if old is not None and old is not client
        ]
        self._clients[account_id] = client
        for old in replaced:
            asyncio.create_task(self.close_temporary(old))

    async def ensure_connected(self, account_id: str) -> TelegramClient | None:
        """Reconnect an active account and verify its identity before use."""
        account = await self.database.get_account_by_id(account_id)
        if not account or account["status"] != "active":
            return None
        if account.get("user_status") != "active":
            client = self._clients.pop(account_id, None)
            if client is not None:
                await self.close_temporary(client)
            return None

        client = self._clients.get(account_id)
        if client is None:
            try:
                session = self.cipher.decrypt(
                    str(account["session_ciphertext"]), int(account["user_id"]), account_id
                )
            except SessionDecryptionError:
                await self.database.mark_account_reauth_required(account_id)
                raise
            client = TelegramClient(StringSession(session), self.api_id, self.api_hash)

        try:
            if not client.is_connected():
                await client.connect()
            if not await client.is_user_authorized():
                self._clients.pop(account_id, None)
                await self.close_temporary(client)
                await self.database.mark_account_reauth_required(account_id)
                return None

            me = await client.get_me()
            if me is None or int(me.id) != int(account["telegram_user_id"]):
                self._clients.pop(account_id, None)
                await self.database.mark_revocation_pending(int(account["user_id"]), account_id)
                try:
                    await self._revoke_account(account, client)
                except Exception as exc:
                    LOGGER.error(
                        "Identity-mismatched Telegram session is awaiting revocation (%s)",
                        type(exc).__name__,
                    )
                    raise AccountRevocationPendingError(
                        "Telegram session identity mismatch; remote logout remains pending"
                    ) from exc
                return None

            self._clients[account_id] = client
            return client
        except SessionDecryptionError:
            raise
        except Exception:
            # Only previously verified client sessions can remain in the active pool.
            if client.is_connected() and account_id in self._clients:
                self._clients[account_id] = client
            else:
                await self.close_temporary(client)
            raise

    async def disconnect_user(self, user_id: int) -> None:
        """Disconnect a suspended user's cached client without revoking its Telegram session."""
        account = await self.database.get_account(user_id)
        if not account or account["status"] != "active":
            return
        account_id = str(account["id"])
        async with self.operation(account_id):
            client = self._clients.pop(account_id, None)
            if client is not None:
                await self.close_temporary(client)

    async def logout(self, account_id: str) -> None:
        """Disable service use first, then confirm remote logout before erasing the session."""
        async with self.operation(account_id):
            account = await self.database.get_account_by_id(account_id)
            if account is None:
                return
            if account["status"] == "active":
                await self.database.mark_revocation_pending(int(account["user_id"]), account_id)
            elif account["status"] != "revocation_pending":
                raise RuntimeError("Account has no active or revocation-pending session")
            client = self._clients.pop(account_id, None) or self._revocation_clients.get(account_id)
            await self._revoke_account(account, client)

    async def confirm_manual_revocation(self, user_id: int, account_id: str) -> None:
        """Forget local state only after the owner confirms Telegram Devices revocation."""
        async with self.operation(account_id):
            account = await self.database.get_account_by_id(account_id)
            if (
                not account
                or int(account["user_id"]) != user_id
                or account["status"] != "revocation_pending"
            ):
                raise RuntimeError("No matching revocation-pending account exists")
            client = self._revocation_clients.pop(account_id, None)
            if client is not None:
                await self.close_temporary(client)
            await self.database.mark_account_revoked(user_id, account_id)

    async def retry_pending_revocations(self) -> None:
        """Retry pending remote logouts without exposing those clients to service code."""
        rows = await self.database.get_revocation_pending_accounts()
        for account in rows:
            account_id = str(account["id"])
            try:
                async with self.operation(account_id):
                    current = await self.database.get_account_by_id(account_id)
                    if current and current["status"] == "revocation_pending":
                        await self._revoke_account(
                            current, self._revocation_clients.get(account_id)
                        )
            except Exception as exc:
                LOGGER.warning(
                    "Telegram revocation remains pending for account %s (%s)",
                    account_id,
                    type(exc).__name__,
                )

    async def _revoke_account(
        self, account: dict[str, Any], client: TelegramClient | None
    ) -> None:
        account_id = str(account["id"])
        user_id = int(account["user_id"])
        if client is None:
            ciphertext = account.get("session_ciphertext")
            if not ciphertext:
                raise RuntimeError("No encrypted session is available for remote revocation")
            session = self.cipher.decrypt(str(ciphertext), user_id, account_id)
            client = TelegramClient(StringSession(session), self.api_id, self.api_hash)

        # Keep all revocation-only clients in their isolated pool, never _clients.
        self._clients.pop(account_id, None)
        self._revocation_clients[account_id] = client
        try:
            if not client.is_connected():
                await client.connect()
            if not await client.is_user_authorized():
                await self.database.mark_account_revoked(user_id, account_id)
                self._revocation_clients.pop(account_id, None)
                await self.close_temporary(client)
                LOGGER.info("Telegram already reports the pending session as unauthorized")
                return
            result = await client.log_out()
            if result is False:
                raise RuntimeError("Telegram did not confirm remote session revocation")
            await self.database.mark_account_revoked(user_id, account_id)
            self._revocation_clients.pop(account_id, None)
            await self.close_temporary(client)
            LOGGER.info("Telegram session remotely revoked for account %s", account_id)
        except Exception:
            # Preserve the encrypted recovery record and this client for a later retry.
            self._revocation_clients[account_id] = client
            if client.is_connected():
                await self.database.mark_revocation_pending(user_id, account_id)
            raise

    async def close_all(self) -> None:
        clients = list({id(client): client for client in (*self._clients.values(), *self._revocation_clients.values())}.values())
        self._clients.clear()
        self._revocation_clients.clear()
        for client in clients:
            await self.close_temporary(client)

    async def close_temporary(self, client: TelegramClient) -> None:
        try:
            await client.disconnect()
        except Exception as exc:
            LOGGER.warning(
                "Failed to close a Telegram client during shutdown (%s)", type(exc).__name__
            )
