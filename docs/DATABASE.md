# Database Design

This document describes the schema implemented by the versioned SQL migrations in `migrations/` and the persistence methods in `src/timepulse/database.py`.

## Goals

- Any Telegram user can self-register by starting the bot in a private chat; `OWNER_TELEGRAM_ID` remains the single configured owner and all other users are `member`.
- Every user currently owns at most one active/pending Telegram account; the schema and repository enforce ownership through `user_id` and composite foreign keys.
- Each service instance belongs to exactly one user and one Telegram account.
- MTProto session material is persisted only as authenticated ciphertext.
- Schema changes are migration-based and never silently applied by ad-hoc table edits.

## SQLite policy

Use SQLite with aiosqlite for one application process and one persistent local database file.

- Foreign-key enforcement is enabled on the application connection.
- WAL mode is enabled for concurrent reads and controlled writes.
- A finite `busy_timeout` is configured.
- `synchronous=FULL` is used because account-session commits are security-critical.
- WAL autocheckpointing and a controlled checkpoint on shutdown limit journal growth.
- The database parent directory and file are restricted to owner-only permissions where supported by the host filesystem. Use a dedicated data directory; pointing `DATABASE_PATH` at a shared directory restricts that directory.
- Database access is serialized through one asyncio lock around transactions and reads.
- Write transactions use `BEGIN IMMEDIATE` and remain short.
- SQL parameters are bound, never interpolated from user input.
- Online backup uses SQLite's backup API.

Do not share one SQLite file between application replicas or network-mounted multi-host processes. Move to PostgreSQL before that deployment model is introduced.

## Tables

### `users`

One row represents an identity allowed to use the TimePulse bot.

- `id`: internal integer primary key.
- `telegram_user_id`: unique numeric Telegram ID.
- `role`: `owner` or `member`.
- `status`: `active`, `suspended` or `deleted`.
- `created_at`, `updated_at`: UTC ISO-8601 timestamps.

A partial unique index allows at most one non-deleted owner. Startup bootstraps the configured `OWNER_TELEGRAM_ID`. On private `/start`, `get_or_create_user` atomically inserts a member row or returns the existing active profile. Suspended/deleted profiles are not silently reactivated, and a role conflict is rejected.

### `telegram_accounts`

- `id`: internal UUID string.
- `user_id`: owning TimePulse user.
- `telegram_user_id`: Telegram identity bound to the account. It is null before login and after revocation. During the short `revocation_pending` recovery stage it contains the requesting user's expected Telegram ID, not a claim that the remote identity has already been verified; `active` is written only after an exact MTProto identity check.
- `status`: `pending_auth`, `active`, `reauth_required`, `revocation_pending` or `revoked`.
- `session_ciphertext`: versioned AES-GCM envelope, never plaintext. A session may temporarily be stored while the row is `revocation_pending` immediately after Telegram sign-in and before identity verification; it is promoted to `active` only after verification.
- `session_key_id`, `session_format_version`: encryption metadata.
- timestamps for creation, update and last successful connection.

A unique Telegram ID prevents one Telegram account from accidentally being linked to two TimePulse users. `(user_id, id)` is unique to support composite ownership foreign keys.

The initial application policy permits one active account for the single owner. The schema does not assume that future users will have the same account limit.

### `service_instances`

Each row belongs to a composite `(user_id, account_id)` reference.

- `service_key`: stable implementation identifier, currently `last_name_clock`.
- `enabled`: explicit on/off flag.
- `status`: `stopped`, `running`, `paused` or `error`.
- `config_json`: reserved for future service settings; currently always `{}` and never credentials.
- `last_run_at`, `last_success_at`, `next_run_at`.
- `last_error_code`: sanitized stable code, not an exception traceback.

`(account_id, service_key)` is unique. The service display name and implementation remain in Python code.

### `auth_challenges`

- challenge UUID, user and pending-account ownership;
- SHA-256 hash of the high-entropy browser-link token;
- optional SHA-256 hash of the browser-session token;
- state, attempt count, created/expiry/redeemed/completed timestamps.

The login code, phone number, `phone_code_hash`, password, Telethon client and plaintext session never enter this table. A partial unique index permits one pending challenge per user. Challenge redemption is transactional and single-use.

### `platform_settings`

A singleton row stores owner-controlled admission policy:

- `registration_enabled`: whether new member profiles may be created through private `/start` (defaults to enabled).
- `max_members`: maximum number of registered member profiles, excluding the owner; `NULL` means unlimited.
- `updated_at`: last policy change.

The capacity counts suspended members as registered members. Lowering the cap below the current count does not delete or suspend existing profiles; it only blocks additional registrations. The configured owner can still access the bot when public registration is closed.

### `schema_migrations`

Stores the monotonically increasing migration version, migration name and UTC application timestamp. Released migration files are immutable; future schema changes add a new migration. `0002_user_management.sql` creates and seeds `platform_settings` without changing existing user, account, session or service rows.

## Ownership rules

- Every account is owned by one `users.id`.
- Every service instance references both the owner and account using a composite foreign key.
- User-facing application queries require the resolved owner ID, even in the single-user release. A few internal lookups use the account UUID directly after ownership has been established.
- The bot resolves the incoming private-chat actor to their own active `users.id`; only `/start` can create a new member profile. All commands and callbacks use that resolved user ID for account and service queries.
- Owner management commands and callbacks re-check the active owner role. Database updates only permit `role='member'`, so the owner cannot suspend or reactivate themselves through member controls.
- Suspending a member atomically changes their status, disables their services and cancels pending login challenges. The bot then cancels any in-memory login flow and disconnects the cached Telethon client without remotely logging out or deleting the encrypted session. Re-activation leaves services paused until the member explicitly enables them again.
- Authentication verifies the contact owner and final MTProto identity against the same stored Telegram user ID. Session encryption binds ciphertext to both internal user ID and account ID.
- The database owner bootstrap refuses implicit reassignment.

## Authentication and restart behavior

Phone number, `phone_code_hash`, temporary Telethon client, login code and 2FA password remain in memory only. On startup, pending challenges are cancelled and unauthenticated pending-account rows are deleted. If Telegram had already accepted sign-in, the account row retains only an encrypted recovery session in `revocation_pending`; startup attempts to revoke it and clears it only after remote logout is confirmed or Telegram reports that it is no longer authorized. The owner requests a new link after cleanup.

## Backups

The database stores encrypted account sessions and remains sensitive. Use SQLite's online backup API or a controlled shutdown/checkpoint, not a naive copy of only the main `.sqlite3` file during writes. Keep the session encryption key separate from the database and its backups. Losing that key makes saved sessions unrecoverable.

Restoring a backup is a manual operator procedure, not an application feature: stop the process, replace the database file with the backup (removing stale `-wal` and `-shm` files), restrict permissions to the owner, keep the same `SESSION_ENCRYPTION_KEY` and key ID, then start and verify `/start` and `/status`. A restore drill has not been performed yet.
