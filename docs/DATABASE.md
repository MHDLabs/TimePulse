# Database Design

> This document defines the planned data model and storage rules. It is a design contract for implementation, not evidence that a database or migration has already been created.

## Goals

The first release uses SQLite on one persistent host and serves one configured owner. The schema must nevertheless model ownership explicitly from the first migration so that future multi-user support does not require replacing every table.

Multi-user-ready does **not** mean multi-user access is enabled. Version 1 must reject every Telegram user other than OWNER_TELEGRAM_ID.

The database layer must isolate every user's records, support one user owning multiple connected Telegram accounts in the future, associate each service instance with exactly one account and owner, store MTProto session material only as authenticated ciphertext, track schema versions, and remain behind repositories.

## Database choice

Use SQLite with aiosqlite in the single-process deployment.

Required connection settings:

- Enable foreign-key enforcement on every connection.
- Use WAL mode for concurrent readers and controlled writes.
- Set a finite busy_timeout.
- Keep write transactions short.
- Use parameterized SQL only.
- Use explicit transactions for operations that update related records.
- Define a deliberate connection policy; do not share one SQLite connection concurrently without coordination.

SQLite is appropriate while one application process owns one local database file. Do not mount the same SQLite file across multiple application replicas or use it as a distributed database. Revisit PostgreSQL when multiple app processes, multiple hosts, or sustained concurrent writes become necessary.

## Entities

### users

One row represents an identity allowed to use the TimePulse bot.

| Field | Purpose |
| --- | --- |
| id | Internal primary key. |
| telegram_user_id | Numeric Telegram user ID; unique and immutable after creation. |
| role | Initial values: owner, member. |
| status | Initial values: active, suspended, deleted. |
| created_at, updated_at | UTC timestamps. |

Version 1 bootstraps exactly one owner from OWNER_TELEGRAM_ID. It must not expose public registration or silently convert an unknown user into an owner. If the configured owner conflicts with existing database state, startup must stop and require an explicit repair.

A partial unique index must prevent more than one row with the owner role.

### telegram_accounts

One row represents a Telegram account connected through MTProto.

| Field | Purpose |
| --- | --- |
| id | Internal account ID, preferably a UUID. |
| user_id | Owner of this account; foreign key to users. |
| telegram_user_id | Verified Telegram account ID; unique. May be null only while an account is pending authentication. |
| status | pending_auth, active, reauth_required, revocation_pending, or revoked. |
| session_ciphertext | Authenticated encrypted session envelope; nullable when not connected. |
| session_key_id | Identifier of the environment-provided key used for encryption. |
| session_format_version | Version of the encrypted envelope format. |
| created_at, updated_at, last_connected_at | UTC timestamps. |

Never persist the phone number merely for convenience. Keep it in memory during login unless a documented feature later proves persistent storage necessary.

Use a unique constraint on telegram_user_id so one Telegram account cannot accidentally be attached to multiple TimePulse users. Also expose a unique composite key on (user_id, id) so dependent tables can enforce ownership with composite foreign keys.

The first release supports one connected account for its only owner. The schema may support more later, but account limits must be enforced by application policy, not by assuming the first release is multi-account.

### service_instances

One row represents one configured service for one Telegram account.

| Field | Purpose |
| --- | --- |
| id | Internal primary key. |
| user_id, account_id | Composite ownership reference to telegram_accounts(user_id, id). |
| service_key | Stable code identifier, for example last_name_clock. |
| enabled | Boolean flag. |
| status | stopped, running, paused, or error. |
| config_json | Validated service-specific configuration; never secrets or session material. |
| last_run_at, last_success_at, next_run_at | UTC timestamps. |
| last_error_code | Sanitized machine-readable error code, not a raw exception or credential. |
| created_at, updated_at | UTC timestamps. |

Enforce uniqueness on (account_id, service_key). A service's display name and implementation belong in the static Python service registry, not in user-editable database rows.

### auth_challenges

One row represents a temporary browser authentication flow.

| Field | Purpose |
| --- | --- |
| id | Random internal challenge ID. |
| user_id, account_id | Owner and pending account relationship. |
| token_hash | Hash of the high-entropy link token; unique. |
| browser_session_hash | Hash of the browser session token issued after link exchange; nullable until redeemed. |
| status | pending, completed, expired, failed, or cancelled. |
| attempt_count | Failed code/password attempt count. |
| created_at, expires_at, redeemed_at | UTC timestamps. |

Do not store the login code, 2FA password, phone number, Telethon client, or phone_code_hash in this table. Those are transient authentication state and remain in process memory only.

Create indexes for challenge lookup by token hash and expiry cleanup. A partial unique index should allow at most one active challenge per user in version 1. Challenge transitions must be atomic.

### schema_migrations

| Field | Purpose |
| --- | --- |
| version | Unique monotonically increasing migration number. |
| name | Migration name. |
| applied_at | UTC timestamp. |

Migration files are ordered and immutable after release. Never edit an already-applied migration to change an existing database; add a new migration instead.

## Relationships

~~~text
users 1 ──────── N telegram_accounts
telegram_accounts 1 ──────── N service_instances
users 1 ──────── N auth_challenges
telegram_accounts 1 ──────── N auth_challenges
~~~

All account-owned records must be scoped by user_id. Use composite foreign keys where practical so a service instance or challenge cannot reference an account belonging to a different user.

## Version 1 restrictions

The database schema is future-ready, but application authorization remains single-user:

- Bootstrap only the owner identified by OWNER_TELEGRAM_ID.
- Reject all other bot users before running business logic or querying private account data.
- Allow at most one connected account and one active authentication challenge for the owner.
- In the initial contact-sharing flow, the shared contact must belong to the bot sender. The authenticated MTProto user ID must match that same owner.
- Do not provide invite, registration, role-management, or user-deletion UI yet.

Future multi-user support requires explicit onboarding, account ownership verification, quotas, lifecycle management, and tests for cross-user isolation.

## Repository and transaction rules

Create repositories such as UserRepository, AccountRepository, ServiceRepository, and ChallengeRepository. Their public methods must receive an explicit user_id or an equivalent authenticated ownership context for private data access.

Required behavior:

- Fetching an account by ID also checks its owner.
- Updating a service instance checks the owner and account relationship in the same transaction.
- A challenge cannot be redeemed by a different user or used after expiry.
- Revocation disables dependent services before the account session is removed.
- Identity mismatch never writes an active session.

Do not pass raw database connections into bot handlers or service implementations.

## Startup and migrations

At startup:

1. Open the database at DATABASE_PATH.
2. Apply connection pragmas, including foreign keys and WAL.
3. Acquire the startup/migration lock and apply pending migrations in order, each transactionally.
4. Verify the migration history and required schema.
5. Bootstrap or validate the configured owner without overwriting conflicting identity data.
6. Validate stored account/session state before starting services.

If migration or owner validation fails, stop startup. Do not continue with a partially initialized or ambiguously owned database.

## Session encryption boundary

The database stores only an encrypted session envelope. Encryption and decryption belong to the security/session-storage layer, not to repositories or bot handlers.

Use AES-256-GCM through cryptography with:

- a 32-byte key decoded from SESSION_ENCRYPTION_KEY;
- a fresh cryptographically random 96-bit nonce for every encryption;
- authenticated associated data binding the envelope to its account ID, owner ID, and format version;
- a key identifier stored beside the ciphertext;
- strict rejection when the key, authentication tag, owner binding, or format version is invalid.

The key is never stored in SQLite or in the same backup as the database. See [../SECURITY.md](../SECURITY.md).

## Backups and maintenance

Use SQLite's online backup API or a controlled quiesce/checkpoint procedure to create consistent exports. Do not copy only the main database file while the application is writing in WAL mode. If restoring a raw file-level backup, keep the database and its matching WAL/SHM files together.

Encrypt exports that contain account data, restrict access, and keep the encryption key separate. Test restoration periodically. A backup that cannot be decrypted with the intended key is not a verified backup.

## Future migration to PostgreSQL

Repositories are the portability boundary. Application services must not depend on SQLite-specific SQL or connection objects. A later PostgreSQL migration will still require schema and query adaptation, but it should not require rewriting bot handlers or service business logic.
