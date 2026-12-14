# Development Guide

> These conventions apply to the planned Python implementation. The repository currently contains documentation only.

## Runtime and dependencies

- Python 3.11 or newer.
- asyncio as the single application runtime.
- aiogram for the Telegram Bot API.
- Telethon for MTProto.
- aiohttp for the temporary authentication endpoint.
- aiosqlite for asynchronous SQLite access.
- cryptography for AES-GCM session encryption.
- pytest and pytest-asyncio for tests.
- Ruff for linting and formatting.

Use stable releases and pin exact production dependency versions when implementation begins. Keep a single authoritative dependency declaration in pyproject.toml and commit the selected lock file. Do not maintain multiple conflicting dependency lists. Confirm the Bot-Hosting template's install/startup contract before choosing the final deployment command.

## Planned repository layout

~~~text
TimePulse/
├── main.py
├── pyproject.toml
├── uv.lock
├── .env.example
├── src/
│   └── timepulse/
│       ├── __init__.py
│       ├── app.py
│       ├── config.py
│       ├── core/
│       │   ├── lifecycle.py
│       │   ├── scheduler.py
│       │   └── registry.py
│       ├── bot/
│       │   ├── handlers/
│       │   ├── keyboards/
│       │   └── middleware.py
│       ├── auth/
│       │   ├── service.py
│       │   ├── challenges.py
│       │   └── routes.py
│       ├── telegram/
│       │   ├── client_manager.py
│       │   └── sessions.py
│       ├── db/
│       │   ├── database.py
│       │   ├── repositories/
│       │   └── migrations/
│       ├── services/
│       │   ├── base.py
│       │   └── last_name/
│       │       ├── service.py
│       │       └── formatter.py
│       └── security/
│           ├── encryption.py
│           └── logging.py
├── tests/
│   ├── unit/
│   └── integration/
└── docs/
~~~

This is a starting boundary map, not a requirement to create empty files for every future module in the first commit. Add modules when they have real responsibilities. Keep files cohesive; split a module when unrelated responsibilities begin to accumulate.

## Module contracts

- main.py is a thin entry point.
- app.py assembles dependencies and owns startup/shutdown.
- config.py is the only place that reads and validates environment variables.
- Bot handlers call application services, not SQL or Telethon directly.
- HTTP handlers call authentication services, not repositories directly.
- Repositories own SQL and transactions; they do not know about aiogram or HTTP.
- The account manager owns Telethon client creation, restoration, and disconnection.
- Service implementations depend on narrow interfaces, not on bot handlers.
- The service registry is static code; database rows hold per-account service configuration and status.

Public boundaries use type hints and explicit data structures. Avoid global mutable state and hidden singletons.

## Configuration

Validate required variables at startup and fail before polling begins if configuration is invalid.

| Variable | Required | Notes |
| --- | --- | --- |
| BOT_TOKEN | yes | BotFather token. |
| OWNER_TELEGRAM_ID | yes | Numeric owner ID for version 1. |
| API_ID | yes | Telegram application ID. |
| API_HASH | yes | Telegram application hash. |
| SESSION_ENCRYPTION_KEY | yes | Base64-encoded 32-byte key. |
| SESSION_ENCRYPTION_KEY_ID | yes | Non-secret identifier for the active encryption key. |
| PUBLIC_BASE_URL | yes | Canonical HTTPS base URL. |
| DATABASE_PATH | no | Default: data/timepulse.sqlite3. |
| AUTH_LINK_TTL | no | Default: 300 seconds. |
| AUTH_MAX_ATTEMPTS | no | Default: 5. |
| LOG_LEVEL | no | Default: INFO. |
| SERVER_PORT | host | Set by Bot-Hosting; do not hard-code. |

The encryption key must decode to exactly 32 bytes. A new random key is generated for each deployment; it must be backed up securely and separately from SQLite. Losing the key makes encrypted sessions unrecoverable.

## Database and migrations

Use SQLite with aiosqlite. Keep migrations as ordered, immutable SQL files under db/migrations/, tracked in schema_migrations. Apply each migration transactionally. Never modify a migration that has already been applied to a deployed database.

Repositories must require an explicit owner scope for private data. Unit tests must prove that a user cannot fetch or mutate another user's account, service, or challenge. See [DATABASE.md](DATABASE.md).

## Async and lifecycle rules

- Use one event loop for aiogram, Telethon, aiohttp, the scheduler, and database access.
- Do not call synchronous network or disk operations on the event loop.
- Do not create a new event loop inside handlers.
- Use explicit startup/shutdown ownership for every long-lived task and client.
- Await task cancellation and client disconnection; avoid orphan tasks.
- Prevent overlapping service runs per service instance.
- Keep Telegram FloodWait handling local to the affected account/service operation.

## Testing

Priority unit tests:

- configuration parsing and invalid settings;
- owner authorization and contact ownership;
- repository tenant isolation and foreign-key behavior;
- migrations from an empty database and from the previous schema version;
- challenge token hashing, one-time redemption, expiry, and attempt limits;
- AES-GCM round-trip, tamper detection, wrong-key failure, and account-bound AAD;
- Tehran time formatting and ASCII digits;
- avoiding a profile update when the value is unchanged;
- scheduler overlap prevention and restart recovery.

Integration tests must use fake Telegram clients and fake Bot API boundaries. Never use a real phone number, login code, 2FA password, bot token, or production session in automated tests.

A live Telegram/hosting check is separate from automated tests and must be explicitly recorded as such.

## Code quality and commits

Use Ruff for lint/format checks and pytest for tests. Keep modules focused and avoid oversized files. Update English and Persian documentation together whenever the project's status or user-visible behavior changes.

Before committing, inspect the diff, run the relevant test suite, check git status, and verify that no secret, database, session, or generated artifact is included. Use focused commit messages. Never rewrite published Git history.
