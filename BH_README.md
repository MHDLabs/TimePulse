# TimePulse on Bot-Hosting

> **Not deployable yet.** The Python application has not been implemented. This file describes the intended hosting contract for the selected Python Telegram bot template.

Template: https://bot-hosting.net/dash/templates/view/telegram-bot-starter-python

## Application shape

TimePulse will run as one Python process with one coordinated asyncio event loop:

- aiogram bot using long polling;
- Telethon account manager;
- temporary aiohttp login page;
- service scheduler;
- SQLite/aiosqlite repositories.

Long polling is outbound and does not require an inbound Telegram webhook. The only public HTTP feature is the temporary browser login flow. There is no permanent web dashboard.

## Network requirements

- Read the primary port from SERVER_PORT.
- Bind aiohttp to 0.0.0.0.
- Use the platform's primary port only; the bot uses outbound long polling.
- Activate a platform HTTPS domain before testing browser authentication.
- The Edge terminates public HTTPS and forwards plain HTTP to the container.
- Do not enable a separate TLS listener on the primary port.
- Set a fixed canonical PUBLIC_BASE_URL and never generate links from the incoming Host header.

The direct node address is not protected by Edge TLS. The browser authentication flow must reject non-HTTPS access and unexpected hosts.

## Environment variables

Configure these in the hosting Environment/Secrets panel:

~~~env
BOT_TOKEN=
OWNER_TELEGRAM_ID=
API_ID=
API_HASH=
SESSION_ENCRYPTION_KEY=
SESSION_ENCRYPTION_KEY_ID=
PUBLIC_BASE_URL=https://your-deployment-domain
DATABASE_PATH=data/timepulse.sqlite3
AUTH_LINK_TTL=300
AUTH_MAX_ATTEMPTS=5
LOG_LEVEL=INFO
~~~

SERVER_PORT is supplied by the platform and must not be added as a hard-coded value. Confirm the template's Python runtime and startup/install command when implementation begins.

## Persistent data

Keep SQLite under the persistent deployment files, for example data/timepulse.sqlite3. WAL/SHM companion files may be created while the database is active.

Use SQLite's online backup API or a controlled checkpoint/shutdown to export a consistent backup. Do not copy only the main database file during active writes. Platform restore points are an additional recovery option, not the only backup.

The database contains encrypted MTProto session material. Treat the database and its backups as sensitive. Keep SESSION_ENCRYPTION_KEY outside the repository and separate from all database backups. Losing the key makes stored sessions unrecoverable.

## First-release limits

- Only OWNER_TELEGRAM_ID can use the bot.
- The database schema is multi-user-ready, but public registration and multi-user access are disabled.
- One connected Telegram account is supported.
- Pending login challenges do not survive a process restart; the owner starts authentication again.

See [docs/HOSTING.md](docs/HOSTING.md), [docs/DATABASE.md](docs/DATABASE.md), and [SECURITY.md](SECURITY.md).
