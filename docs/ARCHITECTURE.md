# Architecture

> This document defines the planned architecture. No Python application code has been implemented yet.

## Product constraints

- The Telegram bot is the only permanent management interface.
- The browser is used only for temporary account authentication.
- One Python process and one asyncio event loop coordinate the application.
- The first release has one configured owner and one connected account.
- The database schema is multi-user-ready, but multi-user access is disabled in version 1.
- The application must remain modular and small enough for modest Bot-Hosting resources.

## Runtime overview

~~~text
                    Telegram Bot API
                           ▲
                           │ Long Polling
                           │
                    ┌──────┴──────┐
                    │ aiogram Bot │
                    └──────┬──────┘
                           │ application services
 ┌─────────────────────────▼──────────────────────────┐
 │                  TimePulse Core                    │
 │ configuration · access control · lifecycle         │
 │ service registry · scheduler · account manager      │
 └───────────────┬──────────────────┬─────────────────┘
                 │                  │
        ┌────────▼────────┐  ┌──────▼────────────┐
        │ Telethon        │  │ aiohttp           │
        │ MTProto clients │  │ temporary auth UI │
        └────────┬────────┘  └──────┬────────────┘
                 │                  │
                 └────────┬─────────┘
                          │
                 ┌────────▼─────────┐
                 │ Storage boundary │
                 │ repositories     │
                 │ SQLite/aiosqlite │
                 └──────────────────┘
~~~

The bot uses outbound long polling, so it does not need an inbound webhook route. The only public HTTP route is the short-lived authentication flow, served on the platform's primary port.

## Component responsibilities

| Component | Responsibility |
| --- | --- |
| app / lifecycle | Assemble dependencies, start and stop resources in order, handle signals. |
| Configuration | Parse and validate environment settings once at startup. |
| Bot | Telegram handlers, keyboards, owner checks, and user-facing status. |
| Access control | Resolve the Telegram actor to an active TimePulse user and enforce version 1 owner-only policy. |
| Authentication | Challenge lifecycle, temporary login state, browser endpoints, and identity verification. |
| Account manager | Create, restore, validate, reconnect, and close Telethon clients by internal account ID. |
| Session storage | Encrypt/decrypt StringSession material before database persistence. |
| Database | Migrations, transactions, and owner-scoped repositories. |
| Service registry | Register available service implementations by stable service key. |
| Scheduler | Coordinate service runs, avoid overlap, and recover enabled services after restart. |
| Service implementations | Perform one account utility without depending on bot or HTTP internals. |
| Logging | Structured operational events with mandatory secret redaction. |

## Dependency direction

Keep dependencies pointing inward:

- Bot handlers call application services; they do not issue SQL or create Telethon clients directly.
- HTTP handlers call authentication services; they do not access the database directly.
- Service implementations receive a narrow account-operation interface and validated configuration.
- Repositories know about SQLite but not aiogram, Telethon, or HTTP requests.
- The account manager owns Telethon client lifetimes.
- The service registry is code-defined. The database stores user-specific service instances and settings, not executable plugin code.

This boundary makes unit testing possible without a real Telegram account.

## Multi-user data model and version 1 policy

The database models users, telegram_accounts, service_instances, auth_challenges, and schema_migrations. Account-owned rows carry explicit ownership references. See [DATABASE.md](DATABASE.md).

Version 1 bootstraps the single user identified by OWNER_TELEGRAM_ID and rejects every other Telegram actor. It allows one connected account and one active login flow. Do not implement registration or invites during the first release.

Future multi-user support will require onboarding, role and quota policy, ownership-safe account linking, rate limits, and cross-user isolation tests. A multi-user schema alone does not grant access.

## Account manager

The manager is keyed by the internal telegram_accounts.id, not by a global singleton. Version 1 has one active client; the interface should not prevent a future manager from supervising multiple accounts.

For an active account, the manager:

1. loads the encrypted StringSession envelope;
2. decrypts it using the configured key and account-bound associated data;
3. creates a Telethon client in memory;
4. connects and verifies that the client is authorized;
5. checks get_me().id against the stored Telegram account ID;
6. exposes a narrow operation interface to services.

A missing, invalid, or mismatched session marks the account as needing re-authentication and prevents its services from starting. Never silently create a fresh unauthenticated client and treat it as connected.

Pending login clients are temporary and separate from restored active-account clients.

## Service registry and scheduler

Each service implementation has a stable key and a small contract for validation, start, stop, status, and execution. The initial service key is last_name_clock.

The registry is static Python code. Per-account enablement and validated configuration are stored as service instances in SQLite.

The scheduler is one application-owned supervisor, not an independent infinite loop in every handler. It must restore enabled service instances after account validation, prevent concurrent runs for the same service instance, isolate failures, persist last-run and next-run state, respect Telegram FloodWait values without retrying early, and cancel tasks cleanly during shutdown.

Version 1 is a single process, so in-memory task ownership is sufficient. Multi-process deployment would require a distributed lease/queue design and is out of scope.

## First service: Last Name clock

The service computes the desired value using ZoneInfo("Asia/Tehran"), formats it as HH:MM with ASCII digits, reads the current profile value, and sends an edit only when the value differs.

A one-minute cadence is the initial target and must be validated against Telegram's real account limits. FloodWait is authoritative: pause the affected operation for the server-provided duration. Do not let one account's wait block bot polling or unrelated application tasks.

## Application lifecycle

### Startup

1. Load and validate configuration.
2. Create the database connection and apply migrations.
3. Bootstrap/validate the one configured owner.
4. Load account metadata and decrypt/validate the stored session, if present.
5. Start the aiohttp listener on 0.0.0.0:$SERVER_PORT.
6. Start the bot's long-polling task.
7. Start services only for accounts whose sessions have been verified.
8. Mark the application ready only after required resources are healthy.

A missing mandatory secret, incompatible database, failed migration, or ambiguous owner state must stop startup.

### Shutdown

1. Stop accepting new authentication flows.
2. Stop scheduling new service runs and cancel/await active tasks safely.
3. Persist any updated StringSession state through the encrypted storage boundary.
4. Disconnect temporary and active Telethon clients.
5. Stop bot polling and close the Bot API session.
6. Close aiohttp and database resources.

Use bounded shutdown timeouts, but never log session strings or pending login credentials.

## Hosting boundary

Bot-Hosting's Edge terminates public HTTPS and forwards HTTP to the primary port. The application reads SERVER_PORT, binds to 0.0.0.0, validates the configured public host and expected forwarded HTTPS context, and builds links only from PUBLIC_BASE_URL. Forwarded client IPs are for rate-limiting hints and diagnostics only, never authentication.

See [HOSTING.md](HOSTING.md), [AUTHENTICATION.md](AUTHENTICATION.md), [DATABASE.md](DATABASE.md), and [../SECURITY.md](../SECURITY.md).
