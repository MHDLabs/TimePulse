"""Tehran-time last-name service implementation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from telethon import functions
from timepulse.telegram_client import TelegramClientManager
from timepulse.time_utils import TEHRAN_TZ, current_tehran_last_name


class AccountNotReadyError(RuntimeError):
    """Raised when the service's Telegram account is unavailable."""


class LastNameService:
    key = "last_name_clock"

    def __init__(self, clients: TelegramClientManager) -> None:
        self.clients = clients

    async def run(self, account_id: str) -> str:
        async with self.clients.operation(account_id):
            client = await self.clients.ensure_connected(account_id)
            if client is None:
                raise AccountNotReadyError("telegram_client_unavailable")

            desired = current_tehran_last_name()
            me = await client.get_me()
            if me is None:
                raise AccountNotReadyError("telegram_identity_unavailable")
            if (me.last_name or "") != desired:
                await client(functions.account.UpdateProfileRequest(last_name=desired))
            return desired


def next_minute_utc(delay_seconds: float | None = None) -> str:
    """UTC timestamp used as the next scheduler due time."""
    if delay_seconds is None:
        local_now = datetime.now(TEHRAN_TZ)
        target = local_now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        return target.astimezone(timezone.utc).isoformat(timespec="seconds")
    target = datetime.now(timezone.utc) + timedelta(seconds=max(1.0, delay_seconds))
    return target.isoformat(timespec="microseconds")
