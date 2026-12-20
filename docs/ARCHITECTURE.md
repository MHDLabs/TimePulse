# Architecture

## Runtime contract

TimePulse is one Python process with one asyncio event loop. The process owns the bot, the temporary HTTP authentication endpoint, Telethon clients, the scheduler and one local SQLite database connection.

```text
Telegram Bot API
      ^
      | outbound long polling
    aiogram
      |
Application services / access policy
      |------------------------------|
      |                              |
   Scheduler                    Authentication
      |                              |
 Last Name service             aiohttp temporary UI
      |                              |
   Telethon <------------------------|
      |
Telegram MTProto

Repositories / aiosqlite / SQLite
```

The bot is the only permanent management interface. The browser page is available only for the short-lived authentication flow; it is not a dashboard.

## Modules

| Module | Responsibility |
|---|---|
| `config.py` | Load and validate environment configuration once. |
| `app.py` | Compose components, start services and shut them down in order. |
| `bot.py` | aiogram handlers, private-chat registration, per-user authorization and Telegram UI. |
| `auth_service.py` | In-memory per-user login state, one-time tokens, code/2FA processing and requester-bound account identity checks. |
| `web_auth.py` | aiohttp routes, HTTPS/Host/Origin checks, browser page and secure cookie. |
| `telegram_client.py` | Restore, own and close persistent Telethon clients. |
| `security.py` | AES-256-GCM session envelope and token hashing. |
| `database.py` | SQLite connection, migrations, transactions, atomic user registration, owner admission policy and tenant-scoped persistence operations. |
| `last_name_service.py` | One operation: set the connected account's last name to Tehran time. |
| `scheduler.py` | Coordinate due service work without creating a loop per service. |
| `time_utils.py` | Time-zone-aware formatting and minute-boundary calculations. |

## Dependency rules

- Bot handlers call application/database methods; they do not issue SQL directly or construct Telethon clients. Owner-only commands and callbacks re-check the configured owner's active role before accessing administrative operations.
- HTTP handlers call `AuthenticationService`; they do not query the database directly.
- The authentication service owns temporary login clients until the account is verified and promoted to active. Once Telegram accepts sign-in, a recovery StringSession is encrypted and stored only under `revocation_pending` so a restart can safely revoke an unfinished login.
- `TelegramClientManager` owns long-lived Telethon client lifetimes. Fully verified account clients live in the active pool; sessions awaiting remote logout live in a separate revocation-only pool and are never returned to service code. Per-account operation locks serialize profile updates, logout and revocation retries.
- Service implementations receive a narrow client manager interface and never depend on aiogram or aiohttp.
- SQL and SQLite details stay inside `database.py`.
- Service implementations are registered in Python code. Database rows contain settings and state, never executable plugin code.

## Startup sequence

1. Validate all required environment values. Startup fails closed on missing or malformed secrets.
2. Open the persistent SQLite file, enable foreign keys/WAL and apply pending migrations.
3. Cancel unfinished browser challenges and remove unauthenticated pending-account rows. Authenticated-but-unverified sessions remain encrypted with `revocation_pending` status.
4. Bootstrap the configured owner. Member profiles are created lazily when users start the bot in a private chat.
5. Restore Telethon sessions in one pass: pending remote-revocation records are retried for logout only, and active sessions are decrypted, reconnected and identity-checked. Such revocation-pending sessions are never promoted to active automatically. A transient network failure is not treated as proof that a session was revoked; the manager can retry restoration lazily.
6. Start aiohttp on `0.0.0.0:$SERVER_PORT`.
7. Start the scheduler, log startup, and begin aiogram long polling. The startup log line therefore appears before polling is established.

## Shutdown sequence

Stop the scheduler, stop the HTTP listener, clean up in-memory authentication flows (persisting and revoking any possibly authorized temporary session), disconnect active and revocation-only Telethon clients without treating a disconnect as logout, close the bot HTTP session, checkpoint SQLite WAL and close the database. Normal process shutdown must not revoke an already verified active Telegram session.

## Multi-user access policy

Private `/start` performs atomic self-registration subject to the owner-controlled registration switch and member capacity. `OWNER_TELEGRAM_ID` receives the single `owner` role; all other users receive `member`. Every bot command and callback resolves the sender's private Telegram ID to an active user row. The login flow requires the shared contact and final MTProto identity to match that same user ID. One connected Telegram account per TimePulse user is supported; Telegram account IDs are globally unique across users. Account and service operations are always scoped by internal `user_id`, and encrypted sessions are bound to both `user_id` and `account_id`.

The owner can inspect a paginated member list and member account/service state, suspend or reactivate members, toggle public registration and set a maximum number of registered members. Suspension disables service rows and cancels pending challenges in one database transaction. The application then cancels matching in-memory authentication flows and disconnects any cached client without revoking the remote Telegram session or deleting its encrypted local envelope. A suspended user's account is excluded from active client restoration and scheduler queries. Reactivation preserves the account/session but leaves services paused until the member enables them again.

## Scheduler behavior

The scheduler runs due work at startup and then wakes at minute boundaries or when the bot enables/disables a service. A successful Last Name run schedules the next minute. `FloodWait` schedules a cooldown for that service; it does not block bot polling or other application components. A transient connection failure is retried at the next minute. Only an unauthorized session, an identity mismatch or a missing Telegram identity pauses the service and requires account re-authentication.

## Persistence and scaling boundary

SQLite is correct for one process and one persistent local file. Do not mount the same SQLite file into multiple replicas. When multiple application processes/hosts or sustained concurrent writes become necessary, migrate the repository layer to PostgreSQL before scaling horizontally.
