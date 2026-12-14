# TimePulse on Bot-Hosting

> **Not deployable yet.** TimePulse is being rewritten in Python and the application code does not exist yet. This file documents the intended deployment shape for the Bot-Hosting template; it is not a claim that the current repository can be deployed or run.

Template: <https://bot-hosting.net/dash/templates/view/telegram-bot-starter-python>

## What the application will be

TimePulse is a Python-based Telegram account utility platform, starting with automated Tehran-time profile updates and designed to support additional account services through a single Telegram bot.

## Planned runtime

- One Python process with a coordinated `asyncio` runtime.
- Telegram Bot via aiogram using long polling (no webhook required).
- Telegram MTProto via Telethon, with a persistent connection.
- A temporary HTTPS authentication endpoint (aiohttp) served by the same application on the single public port provided by the platform. It exists only for login; it is not a permanent web dashboard.
- SQLite for persistent state, stored in a persistent data directory.

## Required environment variables (planned)

```env
BOT_TOKEN=
OWNER_TELEGRAM_ID=
API_ID=
API_HASH=
SESSION_ENCRYPTION_KEY=
PUBLIC_BASE_URL=
DATABASE_PATH=data/timepulse.sqlite3
AUTH_LINK_TTL=300
```

- Set real values only in the hosting platform's environment/secret settings. Never commit them to Git.
- The platform provides its port environment variable; the application must read it instead of hardcoding a port.
- `PUBLIC_BASE_URL` must be the public HTTPS base URL used to build the temporary authentication links.

## Persistent storage

The SQLite database (including the encrypted MTProto session) must live on persistent storage so restarts do not destroy the login or service state. Backups of that data are sensitive: the encrypted session is still an account-level credential protected by `SESSION_ENCRYPTION_KEY`. See [SECURITY.md](SECURITY.md) and [docs/HOSTING.md](docs/HOSTING.md).

## Security considerations

- An MTProto session grants account-level access, not just profile editing. Treat the database and the encryption key accordingly.
- Login codes and two-step verification passwords are entered only on the temporary HTTPS page — never in Telegram chat.
- Authentication links are single-use, short-lived, owner-bound, and stored only as a hash.
