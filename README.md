# ⏰ TimePulse

**TimePulse is a multi-user Python platform for Telegram account utilities.** Each person who starts the bot gets an isolated profile, can connect only their own Telegram account, and can independently enable the Last Name clock (`Asia/Tehran`).

The Telegram bot is the permanent control interface. A small, short-lived HTTPS page is used only to complete Telegram sign-in. Users, Telegram accounts, authentication challenges and service instances are scoped to their owner in the database.

> **Live deployment status (20 December 2026):** TimePulse is running on the Wispbyte free Python hosting tier. The owner reports successful live Telegram account connections for the second and third member users, in addition to the initial owner account. This confirms member account sign-in on that instance; Last Name service activation for both additional members has not been separately confirmed. The owner-management controls in this development branch are not deployed to Wispbyte yet. See [the Wispbyte hosting guide](docs/WISPBYTE_FREE_HOSTING.md).

## ✨ What is implemented

- Telegram bot using aiogram 3 and outbound long polling.
- Telethon account authentication, including Telegram login codes and optional two-step verification.
- A short-lived, single-use browser link. The bearer token is placed in the URL fragment and exchanged for a host-only secure cookie; the page can resume its current step after refresh.
- AES-256-GCM encryption for persisted Telethon StringSessions.
- SQLite/aiosqlite storage, schema migrations, explicit tenant ownership and owner bootstrap.
- A cooperative scheduler and a Tehran-time Last Name service.
- Hosting-neutral HTTP listener using `SERVER_PORT` and `0.0.0.0`, with a verified Wispbyte deployment recipe.
- Bundled `tzdata` so `Asia/Tehran` resolves even on hosts without a system timezone database.
- Open registration through private `/start`; private-chat-only controls resolve every action against the sender's own TimePulse user ID. `/health` remains an unauthenticated process-liveness endpoint.
- Owner-only member management: paginated `/users` view, per-member account/service status, suspension and reactivation, public registration toggle, and a configurable member cap.
- Owner commands: `/users`, `/registration on|off`, and `/userlimit 25|off`. Suspended users' services are stopped, pending login flows are cancelled, and their cached Telethon client is disconnected without revoking or deleting the encrypted session. Reactivation does not automatically restart services.
- Expanded regression coverage for bot access, authentication transitions, HTTP boundaries, scheduler failures, user-management rules, migration behavior, and SQLite backup/restore. CI runs on Python 3.12 and 3.14.

## 🧱 Multi-user policy and limits

- Anyone can register by starting the bot in a private chat. The configured `OWNER_TELEGRAM_ID` remains the single owner; new users receive the `member` role.
- Each user can connect one Telegram account, and the final MTProto identity must exactly match that user's Telegram ID. A Telegram account cannot be linked to two TimePulse users.
- Account sessions are encrypted with user/account-bound AES-GCM context; account, challenge and service queries are scoped to the owning user.
- Each user's Last Name service is initially disabled and must be enabled independently from their bot menu.
- The owner can close public registration or cap the total number of registered member profiles. Suspended members continue to count toward the cap; the owner is excluded. If the cap is lowered below the current count, existing users remain intact and only new registrations are blocked. Invitations and subscription tiers are not implemented. Wispbyte's free resources are finite, so this is not a promise of unlimited concurrent users.
- Phone/code/2FA login state is memory-only and invalidated after restart. If Telegram has already accepted sign-in, an encrypted recovery session stays `revocation_pending` and startup attempts to revoke it; it is never activated without identity verification.
- The app must run as one process against one local persistent SQLite file. Do not run multiple replicas against the same SQLite database.

## 🛠 Requirements

- Python 3.11 or newer (`requires-python = ">=3.11"`). The full test suite passes in CI on Python 3.12 and 3.14, and the live Wispbyte deployment started successfully on Python 3.14.10.
- A Telegram bot token from [@BotFather](https://t.me/BotFather).
- Telegram API ID and API Hash from [my.telegram.org/apps](https://my.telegram.org/apps).
- A persistent writable data directory.
- For browser sign-in in production, a public HTTPS domain with the expected Host, Origin and `X-Forwarded-Proto: https` behavior. The Wispbyte subdomain setup is documented separately.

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

## ☁️ Hosting

### Wispbyte free Python hosting (verified)

The documented Wispbyte deployment uses a private `timepulse.env` file, a persistent local SQLite database and an automatic-pull Startup Command. The exact panel settings, environment template, Startup Command, HTTPS/subdomain notes, troubleshooting history and backup precautions are in **[Wispbyte Free Hosting Guide](docs/WISPBYTE_FREE_HOSTING.md)**.

The verified instance ran Python 3.14.10, completed browser-based Telegram sign-in and operated the Last Name service. Its Startup Command pulls the latest `main` branch on every start and skips dependency installation when the dependency inputs have not changed.

### Other hosting providers

Other providers must supply a persistent writable filesystem, outbound Telegram Bot API/MTProto connectivity, one stable application process and a public HTTPS reverse proxy that preserves the required Host, Origin and `X-Forwarded-Proto: https` contract. The separate [hosting notes](docs/HOSTING.md) and [deployment checklist](docs/DEPLOYMENT_CHECKLIST.md) include the historical Bot-Hosting path; Wispbyte verification does not imply that another provider has been tested.

## 🔐 Environment variables

| Variable | Required | Description |
|---|---:|---|
| `BOT_TOKEN` | Yes | Telegram Bot API token. |
| `OWNER_TELEGRAM_ID` | Yes | Numeric Telegram user ID that receives the `owner` role; all other registered users receive `member`. |
| `API_ID` | Yes | Numeric Telegram MTProto API ID. |
| `API_HASH` | Yes | Private Telegram MTProto API Hash, exactly 32 hexadecimal characters. |
| `SESSION_ENCRYPTION_KEY` | Yes | Canonical padded URL-safe Base64 encoding of exactly 32 random bytes. On the documented Wispbyte setup, leave it empty in `timepulse.env`; the Startup Command loads the persistent key from `.timepulse-session-key`. |
| `SESSION_ENCRYPTION_KEY_ID` | Yes | Non-secret identifier for the active encryption key, up to 64 characters from `A-Za-z0-9._-`. |
| `PUBLIC_BASE_URL` | Yes | Canonical public HTTPS origin only: no credentials, path, query or fragment, and no non-standard port. |
| `DATABASE_PATH` | No | Defaults to `data/timepulse.sqlite3`. |
| `SERVER_PORT` | Yes on hosted deployments | Use the host's primary allocated port. Wispbyte's guide shows where to find it and how to set it in `timepulse.env`; local default is 8000. |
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

See [SECURITY.md](SECURITY.md), [the authentication design](docs/AUTHENTICATION.md), [the database design](docs/DATABASE.md), [the general hosting guide](docs/HOSTING.md) and the [Wispbyte free hosting guide](docs/WISPBYTE_FREE_HOSTING.md).

## 📚 Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Database design](docs/DATABASE.md)
- [Authentication flow](docs/AUTHENTICATION.md)
- [Development guide](docs/DEVELOPMENT.md)
- [General hosting guide](docs/HOSTING.md)
- [Wispbyte free hosting guide](docs/WISPBYTE_FREE_HOSTING.md)
- [Other-provider deployment checklist](docs/DEPLOYMENT_CHECKLIST.md)
- [Roadmap](ROADMAP.md)
- [Persian README](README-fa.md)

## 📄 License

MIT © MHDLabs.
