# ⏰ TimePulse

**TimePulse is a Python-based Telegram account utility platform.** Its first release connects one owner-controlled Telegram account and can automatically set the account's last name to the current time in `Asia/Tehran`.

The Telegram bot is the permanent control interface. A small, short-lived HTTPS page is used only to complete Telegram sign-in. The database is designed with explicit user/account ownership from the first migration, while public multi-user access remains disabled in version 1.

> **Version 1 status:** Python implementation is included. A live Telegram login and Bot-Hosting deployment still require the deployment secrets and a real account-level integration test.

## ✨ What is implemented

- Telegram bot using aiogram 3 and outbound long polling.
- Telethon account authentication, including Telegram login codes and optional two-step verification.
- A short-lived, single-use browser link. The bearer token is placed in the URL fragment and exchanged for a host-only secure cookie; the page can resume its current step after refresh.
- AES-256-GCM encryption for persisted Telethon StringSessions.
- SQLite/aiosqlite storage, schema migrations, explicit tenant ownership and owner bootstrap.
- A cooperative scheduler and a Tehran-time Last Name service.
- Bot-Hosting-compatible HTTP listener using `SERVER_PORT` and `0.0.0.0`.
- Bundled `tzdata` so `Asia/Tehran` resolves even on hosts without a system timezone database.
- Owner-only, private-chat-only bot controls (`/start`, `/status`, `/cancel`) and an unauthenticated `/health` endpoint that only reports process liveness.
- Unit and database tests for core invariants (34 tests at the time of writing). Bot, web-auth, auth-service and scheduler layers do not have dedicated tests yet.

## 🧱 Version 1 limits

- Only `OWNER_TELEGRAM_ID` can use the bot.
- One connected Telegram account is supported.
- The Last Name service is initially disabled and must be enabled from the bot.
- Public registration, invitations, user roles beyond the owner, quotas and multi-user access are not enabled.
- Phone/code/2FA login state is memory-only and invalidated after restart. If Telegram has already accepted sign-in, an encrypted recovery session stays `revocation_pending` and startup attempts to revoke it; it is never activated without identity verification.
- The app must run as one process against one local persistent SQLite file. Do not run multiple replicas against the same SQLite database.

## 🛠 Requirements

- Python 3.11 or newer targeted (`requires-python = ">=3.11"`). The test suite has been verified on Python 3.12; the Bot-Hosting Python 3.14 runtime has not been verified yet.
- A Telegram bot token from [@BotFather](https://t.me/BotFather).
- Telegram API ID and API Hash from [my.telegram.org/apps](https://my.telegram.org/apps).
- A persistent writable data directory.
- For browser sign-in in production, a public HTTPS domain routed through Bot-Hosting Edge.

## 🚀 Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Generate a 32-byte session encryption key:

```bash
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

Fill the required values in `.env`:

```env
BOT_TOKEN=
OWNER_TELEGRAM_ID=
API_ID=
API_HASH=
SESSION_ENCRYPTION_KEY=
SESSION_ENCRYPTION_KEY_ID=primary-2026-12
PUBLIC_BASE_URL=https://your-public-https-domain
DATABASE_PATH=data/timepulse.sqlite3
SERVER_PORT=8000
```

The `.env` file is not loaded automatically. Load it into your shell, then run the app:

```bash
set -a
. ./.env
set +a
python main.py
```

The browser authentication endpoints intentionally reject plain HTTP and unexpected Host/Origin headers. For a local end-to-end login test, use a trusted HTTPS tunnel or a local reverse proxy that provides the same `Host` and `X-Forwarded-Proto: https` contract as the production Edge. Do not weaken the production checks to make local HTTP work.

## ☁️ Deploy from the public GitHub repository

The one-click Bot-Hosting deployment link is:

**[Deploy MHDLabs/TimePulse on Bot-Hosting](https://bot-hosting.net/deploy?source=github&repo=MHDLabs/TimePulse&branch=main&name=TimePulse)**

> The Python implementation is on the public `main` branch. Follow `docs/DEPLOYMENT_CHECKLIST.md` before creating the deployment, and treat the deployment as unverified until the live checks there pass.

In the deployment wizard:

1. Select **Application** and **GitHub** as the source.
2. Use `MHDLabs/TimePulse`, branch `main`, and enable automatic pull on restart.
3. Select Python 3.14 (or another Python version 3.11+; verify the pinned dependencies install on the selected runtime).
4. Keep `main.py` as the entry file. The repository includes `requirements.txt` for dependency installation.
5. Add the environment variables listed below as secrets where appropriate.
6. Activate the public HTTPS domain, then set `PUBLIC_BASE_URL` to that exact base URL.
7. Ensure the deployment has persistent storage for the `data/` directory.
8. Start the app and inspect the console startup logs, then check the public `/health` endpoint.

The application listens on `0.0.0.0:$SERVER_PORT`. Bot-Hosting supplies `SERVER_PORT`; do not hard-code a port. Public TLS terminates at the platform Edge, which forwards HTTP to the application. The bot uses outbound long polling and does not need a separate inbound webhook port.

## 🔐 Environment variables

| Variable | Required | Description |
|---|---:|---|
| `BOT_TOKEN` | Yes | Telegram Bot API token. |
| `OWNER_TELEGRAM_ID` | Yes | Numeric Telegram user ID allowed to operate version 1. |
| `API_ID` | Yes | Numeric Telegram MTProto API ID. |
| `API_HASH` | Yes | Private Telegram MTProto API Hash, exactly 32 hexadecimal characters. |
| `SESSION_ENCRYPTION_KEY` | Yes | Canonical padded URL-safe Base64 encoding of exactly 32 random bytes. |
| `SESSION_ENCRYPTION_KEY_ID` | Yes | Non-secret identifier for the active encryption key, up to 64 characters from `A-Za-z0-9._-`. |
| `PUBLIC_BASE_URL` | Yes | Canonical public HTTPS origin only: no credentials, path, query or fragment, and no non-standard port. |
| `DATABASE_PATH` | No | Defaults to `data/timepulse.sqlite3`. |
| `SERVER_PORT` | Platform | Defaults to 8000 locally; Bot-Hosting supplies it automatically. |
| `AUTH_LINK_TTL` | No | Defaults to 300 seconds; allowed range 60 to 1800. This is the deadline for the whole browser login flow, not only for opening the link. |
| `AUTH_MAX_ATTEMPTS` | No | Defaults to 5 failed code/password attempts; allowed range 1 to 20. |
| `LOG_LEVEL` | No | Defaults to `INFO`. |

Never commit real secret values. Losing `SESSION_ENCRYPTION_KEY` makes persisted sessions unrecoverable. Keep an encrypted, access-controlled copy of the key separate from database backups.

## 🧪 Tests

Install development requirements and run:

```bash
pip install -r requirements-dev.txt
pytest -q
```

## 🔒 Security notes

A Telethon session grants account-level access, not just profile-edit permission. TimePulse never asks for login codes or two-step verification passwords in Telegram chat. It does not log phone numbers, codes, passwords or session strings. The database and backups remain sensitive even though session strings are encrypted. SQLite runs with WAL, a finite busy timeout, serialized operations and full synchronous commits; use a dedicated data directory, because the database parent directory and file are restricted to owner-only permissions where the host permits it.

See [SECURITY.md](SECURITY.md), [the authentication design](docs/AUTHENTICATION.md), [the database design](docs/DATABASE.md) and [the hosting guide](docs/HOSTING.md).

## 📚 Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Database design](docs/DATABASE.md)
- [Authentication flow](docs/AUTHENTICATION.md)
- [Development guide](docs/DEVELOPMENT.md)
- [Hosting guide](docs/HOSTING.md)
- [Production deployment checklist](docs/DEPLOYMENT_CHECKLIST.md)
- [Roadmap](ROADMAP.md)
- [Persian README](README-fa.md)

## 📄 License

MIT © MHDLabs.
