"""Cooperative scheduler for enabled service instances."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from telethon.errors import FloodWaitError

from timepulse.auth_service import AuthenticationService
from timepulse.database import Database, utc_now
from timepulse.last_name_service import AccountNotReadyError, LastNameService, next_minute_utc
from timepulse.time_utils import seconds_until_next_minute
from timepulse.telegram_client import TelegramClientManager

LOGGER = logging.getLogger(__name__)


class ServiceScheduler:
    def __init__(
        self,
        database: Database,
        last_name: LastNameService,
        auth: AuthenticationService,
        clients: TelegramClientManager,
    ) -> None:
        self.database = database
        self.last_name = last_name
        self.auth = auth
        self.clients = clients
        self._wake = asyncio.Event()
        self._stopping = asyncio.Event()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="timepulse-scheduler")

    def wake(self) -> None:
        self._wake.set()

    async def stop(self) -> None:
        self._stopping.set()
        self._wake.set()
        if self._task:
            await self._task
            self._task = None

    async def _run(self) -> None:
        while not self._stopping.is_set():
            self._wake.clear()
            try:
                await self._run_due()
                await self.auth.cleanup_expired()
                await self.clients.retry_pending_revocations()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                LOGGER.error("Scheduler iteration failed (%s)", type(exc).__name__)

            delay = min(60.0, max(1.0, seconds_until_next_minute()))
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=delay)
            except TimeoutError:
                pass

    async def _run_due(self) -> None:
        due = await self.database.get_due_services(utc_now())
        for instance in due:
            if self._stopping.is_set():
                break
            user_id = int(instance["user_id"])
            service_id = str(instance["id"])
            account_id = str(instance["account_id"])
            try:
                if not await self.database.is_service_enabled(user_id, service_id):
                    continue
                value = await self.last_name.run(account_id)
                LOGGER.info("Last Name service completed for account %s (%s)", account_id, value)
                await self.database.mark_service_result(
                    user_id, service_id, True, next_minute_utc()
                )
            except FloodWaitError as exc:
                next_run = (
                    datetime.now(timezone.utc) + timedelta(seconds=max(1, exc.seconds))
                ).isoformat(timespec="seconds")
                await self.database.mark_service_result(
                    user_id, service_id, False, next_run, "telegram_flood_wait"
                )
                LOGGER.warning("Telegram requested a service cooldown of %s seconds", exc.seconds)
            except AccountNotReadyError:
                await self.database.mark_service_result(
                    user_id, service_id, False, None, "telegram_account_unavailable"
                )
                await self.database.mark_account_reauth_required(account_id)
                LOGGER.warning("Last Name service paused because its Telegram client is unavailable")
            except Exception as exc:
                await self.database.mark_service_result(
                    user_id, service_id, False, next_minute_utc(), "telegram_operation_failed"
                )
                LOGGER.warning("Last Name service failed (%s)", type(exc).__name__)
