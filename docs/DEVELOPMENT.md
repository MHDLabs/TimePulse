# Development Guide

## Product boundary

TimePulse is a small private Telegram bot, not a general SaaS platform.

The target product has:
- one configured owner;
- manual approval for every regular user;
- a maximum of five approved regular users at one time;
- the same feature access for every approved user;
- Daily Name, Daily Bio, Bio Clock, Themes, Timezone, Restore and user-scoped Reports.

The target product does not have:
- plans, tiers, subscriptions, payments or paid features;
- public self-registration;
- configurable membership capacity or complex quota management;
- CPU, RAM, disk or container resource monitoring;
- resource alerts or an advanced administration dashboard;
- horizontal scaling or multiple application replicas.

The owner interface should stay limited to pending requests (approve/reject), the approved-user list and access revocation.

## Runtime and dependencies

- Python 3.11 or newer is targeted.
- CI runs the test suite on the Python versions configured in the workflow.
- aiogram handles Telegram Bot API long polling.
- Telethon handles MTProto account authentication and profile operations.
- aiohttp serves the temporary browser authentication flow.
- aiosqlite provides asynchronous SQLite access.
- cryptography provides AES-256-GCM session encryption.
- tzdata provides a portable IANA timezone database fallback.
- pytest and pytest-asyncio are used by the test suite.

requirements.txt is the deployment dependency list. Test-only dependencies are in requirements-dev.txt. pyproject.toml holds project metadata and test/lint configuration. Run the application from the repository root with main.py.

## Project layout

~~~text
TimePulse/
├── main.py
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml
├── .env.example
├── migrations/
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
└── docs/
~~~

The list above describes the current code layout. Add modules only when implementation gives them a real responsibility. Planned profile-engine, restore and reports components may be introduced when those features are implemented; do not create speculative placeholder modules.

## Code rules

- Use one asyncio event loop and one application process.
- Use one persistent SQLite database file.
- Every user-facing query that reads user-owned data takes the resolved user ID.
- Every regular-user command, callback, account operation and automation requires approved access.
- Every owner action re-checks OWNER_TELEGRAM_ID; never trust a button being visible as authorization.
- Approval must atomically enforce the maximum of five approved regular users.
- Do not let pending or blocked users authenticate, run jobs or read account data.
- Keep access status separate from Telegram account/session lifecycle status.
- Never log secrets, login codes, phone numbers, passwords or raw authentication exception payloads.
- Never create a Telethon SQLiteSession on disk; persistent sessions must use StringSession and the encryption boundary.
- Avoid network calls inside database transactions.
- Do not block the event loop with synchronous file, database or network work.
- Keep Telegram bot handlers thin.
- Keep profile automation independent of aiogram and aiohttp.
- All profile mutations go through one Profile Engine and are serialized per account.
- Skip profile updates when the desired value already matches.
- Respect Telegram FloodWait and use bounded retry/cooldown behavior.
- Add a new migration rather than editing a migration that may already exist in a user's database.
- Keep reports, snapshots, automation settings and account queries scoped to their owner.

## Testing and verification

GitHub Actions is the project's verification path. Do not treat documentation changes, successful imports or a successful commit as proof that the application works.

The target CI suite should cover:
- manual approval and owner-only authorization;
- five-user capacity boundaries, including simultaneous approval attempts;
- blocked/pending user denial across bot, authentication and scheduler entry points;
- user/account ownership and isolation;
- Daily Name, Daily Bio, Bio Clock, Themes and timezone calculations;
- profile composition and per-account serialization;
- FloodWait, temporary network errors and restart recovery;
- Restore without overwriting manual profile changes;
- user-scoped activity reports;
- migrations from the current database schema.

Live Telegram authentication, account profile updates and hosting persistence require separate integration evidence. Never claim these are verified based only on CI.

## Dependency updates

Before updating a pinned dependency, review its stable release notes and supported Python versions. Update requirements.txt and use the repository's GitHub Actions workflows for verification. Do not adopt a prerelease dependency for production without an explicit compatibility check.
