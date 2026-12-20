# Development Guide

## Runtime and dependencies

- Python 3.11 or newer targeted. CI runs the full test suite on Python 3.12 and 3.14. The documented Wispbyte deployment was verified on Python 3.14.10; this does not establish compatibility with every other hosting provider.
- aiogram for Telegram Bot API long polling.
- Telethon for MTProto.
- aiohttp for the temporary browser authentication flow.
- aiosqlite for asynchronous SQLite access.
- cryptography for AES-256-GCM session encryption.
- tzdata as a portable IANA timezone database fallback.
- pytest and pytest-asyncio for tests.

Runtime versions are pinned in `requirements.txt`, which is the authoritative deployment dependency list. Test-only dependencies are in `requirements-dev.txt`. `pyproject.toml` holds project metadata (package version 0.1.0; "version 1" in the docs means the first-release scope) and test/lint configuration. The package is not pip-installable as-is; run it from the repository root with `main.py`.

## Local setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
# Fill .env, then export it into this shell:
set -a
. ./.env
set +a
python main.py
```

For unit tests that do not require Telegram credentials:

```bash
pytest -q
```

## Project layout

```text
TimePulse/
├── main.py
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml
├── .env.example
├── migrations/
│   ├── 0001_initial.sql
│   └── 0002_user_management.sql
├── src/timepulse/
│   ├── app.py
│   ├── auth_service.py
│   ├── bot.py
│   ├── config.py
│   ├── database.py
│   ├── last_name_service.py
│   ├── scheduler.py
│   ├── security.py
│   ├── telegram_client.py
│   ├── time_utils.py
│   └── web_auth.py
├── tests/
├── tools/
│   └── backup_database.py
└── docs/
```

Add a module only when it has a real responsibility. Keep files cohesive, avoid circular imports and do not create placeholder modules for speculative features.

## Code rules

- One asyncio event loop and one application process.
- One long-lived SQLite connection serialized through the database lock.
- Every user-facing query that reads user-owned data takes an owner ID.
- Never log secrets or raw authentication exception payloads.
- Never create a Telethon `SQLiteSession` on disk; persistent sessions must pass through `StringSession` and the encryption boundary.
- Avoid network calls inside database transactions.
- Do not block the event loop with synchronous file/database/network work.
- Keep Telegram bot handlers thin.
- Keep service code independent of aiogram and aiohttp.
- Use parameterized SQL.
- Schedule normal service updates against the next Tehran minute boundary, not a fixed 60-second sleep from an arbitrary start time.
- Add migrations rather than editing a migration already applied to a user's database.
- Target coverage includes ownership, authentication state transitions, restart-time revocation recovery and scheduler failure paths. The suite covers configuration, database and migrations, registration policy, owner user controls, suspension behavior, encryption, Telegram client management, time utilities, bot access/menu contracts, browser authentication state transitions, web-auth HTTP boundaries, scheduler failure paths, and SQLite backup/restore. The owner reports successful live Telegram account connections for the second and third members on Wispbyte (20 December 2026); service activation and restart recovery for those member accounts still require separate confirmation.

## Dependency updates

Before updating a pinned dependency, review its stable release notes and supported Python versions. Update `requirements.txt`, run the full test suite, run `ruff check .` and `ruff format --check .` (neither passes yet; do not add new violations), and check the Bot-Hosting runtime compatibility. Do not adopt a prerelease dependency for production without an explicit compatibility test.
