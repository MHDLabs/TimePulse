"""Application composition and coordinated lifecycle."""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import re
import signal

from aiogram import Bot

from timepulse.auth_service import AuthenticationService
from timepulse.bot import TimePulseBot
from timepulse.config import Settings
from timepulse.database import Database
from timepulse.last_name_service import LastNameService
from timepulse.scheduler import ServiceScheduler
from timepulse.security import SessionCipher
from timepulse.telegram_client import TelegramClientManager
from timepulse.web_auth import AuthWebServer

LOGGER = logging.getLogger(__name__)


class SecretRedactionFilter(logging.Filter):
    """Redact configured credentials from all log records that reach the root handler."""

    def __init__(self, secrets: tuple[str, ...] = ()) -> None:
        super().__init__()
        self._secrets = tuple(secret for secret in secrets if secret)

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
            message = re.sub(r"\b\d{6,}:[A-Za-z0-9_-]{20,}\b", "[REDACTED_BOT_TOKEN]", message)
            for secret in self._secrets:
                message = message.replace(secret, "[REDACTED_SECRET]")
            record.msg = message
            record.args = ()
        except Exception:
            record.msg = "[LOG_REDACTED]"
            record.args = ()
        return True


def configure_logging(level: str, secret_values: tuple[str, ...] = ()) -> None:
    handler = logging.StreamHandler()
    handler.addFilter(SecretRedactionFilter(secret_values))
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
    # Telethon debug output is not needed in production and may expose protocol metadata.
    logging.getLogger("telethon").setLevel(logging.ERROR)


async def run_application() -> None:
    # Keep SQLite, WAL/SHM files and any runtime artifacts private by default.
    os.umask(0o077)
    settings = Settings.from_env()
    configure_logging(
        settings.log_level,
        (
            settings.bot_token,
            settings.api_hash,
            base64.urlsafe_b64encode(settings.session_encryption_key).decode("ascii"),
        ),
    )

    database = Database(settings.database_path)
    bot: Bot | None = None
    clients: TelegramClientManager | None = None
    scheduler: ServiceScheduler | None = None
    web_server: AuthWebServer | None = None
    timepulse_bot: TimePulseBot | None = None

    try:
        await database.open()
        owner_id = await database.bootstrap_owner(settings.owner_telegram_id)
        cipher = SessionCipher(settings.session_encryption_key, settings.session_encryption_key_id)
        clients = TelegramClientManager(database, cipher, settings.api_id, settings.api_hash)
        await clients.restore()

        bot = Bot(settings.bot_token)
        auth = AuthenticationService(settings, database, cipher, clients, bot)
        last_name_service = LastNameService(clients)
        scheduler = ServiceScheduler(database, last_name_service, auth, clients)
        timepulse_bot = TimePulseBot(settings, database, auth, clients, scheduler, bot=bot)
        web_server = AuthWebServer(settings, auth)

        await web_server.start()
        scheduler.start()
        LOGGER.info("TimePulse started for configured owner record %s", owner_id)

        shutdown_event = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, shutdown_event.set)
            except (NotImplementedError, RuntimeError):
                pass

        polling_task = asyncio.create_task(timepulse_bot.start(), name="timepulse-telegram-polling")
        shutdown_task = asyncio.create_task(shutdown_event.wait(), name="timepulse-shutdown-waiter")
        done, pending = await asyncio.wait(
            {polling_task, shutdown_task}, return_when=asyncio.FIRST_COMPLETED
        )
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        if polling_task in done:
            await polling_task
    finally:
        LOGGER.info("TimePulse is shutting down")
        if scheduler:
            await scheduler.stop()
        if web_server:
            await web_server.stop()
        if timepulse_bot:
            await timepulse_bot.auth.shutdown()
        if clients:
            await clients.close_all()
        if timepulse_bot:
            try:
                await timepulse_bot.stop()
            except Exception:
                LOGGER.debug("Telegram polling was already stopped")
        elif bot:
            await bot.session.close()
        await database.close()
