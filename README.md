# TimePulse

> TimePulse is a Python-based Telegram account utility platform. It starts with automated Tehran-time profile updates and is designed to grow into a multi-user platform managed through one Telegram bot.

[Persian README](README-fa.md) · [Roadmap](ROADMAP.md) · [Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE.md) · [Authentication](docs/AUTHENTICATION.md) · [Hosting](docs/HOSTING.md) · [Security](SECURITY.md)

## Status

**Documentation and architecture phase.** The legacy JavaScript/Cloudflare Worker implementation has been removed from the working tree; its Git history is preserved. The Python application has not been implemented yet and cannot currently be run or deployed.

The current design prepares the data model for multiple users from the beginning. The first release is intentionally restricted to one configured owner. Multi-user registration, invitations, additional roles, and per-user quotas are future work.

## Product direction

TimePulse uses a Telegram bot as its only permanent management interface. A small HTTPS page is exposed temporarily for Telegram account login. There is no permanent website or web dashboard.

The first release focuses on one service: synchronize the connected Telegram account's Last Name with the current time in Tehran. Future account utilities can reuse the same authentication, account manager, service registry, scheduler, and database boundaries.

## Planned architecture

One Python process and one coordinated asyncio event loop will run:

- **aiogram** for the Telegram bot and long polling.
- **Telethon** for MTProto account authentication and account operations.
- **aiohttp** for the temporary browser-based authentication endpoint.
- **SQLite + aiosqlite** for persistent application data.
- **cryptography** for authenticated encryption of MTProto session material.
- **pytest** for unit and integration tests.

The bot, HTTP server, scheduler, and account manager are separate modules, not separate processes. The hosting platform's primary port is used only by the temporary HTTP authentication endpoint; Telegram bot updates use outbound long polling.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for component boundaries and startup/shutdown behavior.

## Authentication overview

1. The bot authenticates the Telegram user by numeric Telegram user ID. In the first release, only OWNER_TELEGRAM_ID is allowed.
2. The owner shares their own contact. The bot rejects a contact that does not identify the sender.
3. Telethon requests a login code. Telegram chooses the delivery method; the code is not necessarily sent by SMS.
4. The bot sends a random, single-use, short-lived HTTPS link. The login code and, when requested by Telegram, the two-step verification password are entered only in the temporary browser page, never in the bot chat.
5. The authenticated MTProto identity is checked before the session is accepted.
6. The session is encrypted before it is stored in SQLite.

The detailed state machine and security rules are in [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md) and [SECURITY.md](SECURITY.md).

## First service: Tehran-time Last Name

The first service will keep the connected account's Telegram **Last Name** synchronized with the current time in the Asia/Tehran time zone, using a 24-hour clock and standard ASCII digits.

The service must avoid unnecessary profile updates, prevent overlapping runs, respect Telegram FloodWait durations, and expose its status and controls inside the bot. A one-minute schedule is a target to validate against real Telegram behavior, not a promise that Telegram will accept unlimited updates.

## Multi-user-ready data model

The initial database is SQLite, but its schema is tenant-aware from the first migration:

- Every application user has an internal ID and a unique Telegram user ID.
- Every connected Telegram account belongs to an application user.
- Every service instance belongs to a specific account and owner.
- Authentication challenges are bound to one user and one account.
- Repository operations require an explicit owner scope; cross-user access must fail closed.

The first release creates and authorizes only the configured owner. Future multi-user access will require a deliberate onboarding and authorization feature; having a multi-user schema does not automatically enable public registration.

See [docs/DATABASE.md](docs/DATABASE.md).

## Planned hosting

The selected target is the [Bot-Hosting Python Telegram bot template](https://bot-hosting.net/dash/templates/view/telegram-bot-starter-python).

The application will read SERVER_PORT from the platform and bind the HTTP server to 0.0.0.0. The platform Edge terminates public HTTPS and forwards HTTP to the deployment's primary port. The application must validate the expected host and forwarded HTTPS context, use a fixed PUBLIC_BASE_URL when generating links, and never treat forwarded IP headers as authentication.

SQLite and its WAL files must remain on persistent storage. Platform restore points are useful, but a separate SQLite-consistent export is required for critical data. See [docs/HOSTING.md](docs/HOSTING.md) and [BH_README.md](BH_README.md).

## Planned configuration

The implementation will validate environment variables once at startup. Expected settings include:

- BOT_TOKEN
- OWNER_TELEGRAM_ID
- API_ID and API_HASH
- SESSION_ENCRYPTION_KEY and SESSION_ENCRYPTION_KEY_ID
- PUBLIC_BASE_URL
- DATABASE_PATH
- AUTH_LINK_TTL

The hosting-provided SERVER_PORT is read at runtime and is not hard-coded. Real secrets must never be committed to Git.

## Roadmap

Work is divided into documentation finalization, Python foundation, bot foundation, authentication, core lifecycle and service registry, the first profile service, and production verification. Multi-user onboarding is a later product phase. See [ROADMAP.md](ROADMAP.md).

## License

MIT — see [LICENSE](LICENSE).
